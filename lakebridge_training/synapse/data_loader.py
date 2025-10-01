"""DuckDB data loader for Synapse assessment analysis."""

import duckdb
import pandas as pd
from pathlib import Path
import sqlparse
from typing import Dict, List, Any


class SynapseDataLoader:
    """Load and analyze Synapse SQL queries and assessment data."""

    def __init__(self, synapse_dir: str = "."):
        self.synapse_dir = Path(synapse_dir)
        self.con = duckdb.connect(":memory:")
        self._setup_database()

    def _setup_database(self):
        """Initialize DuckDB tables."""
        # Create queries metadata table
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS query_metadata (
                query_file VARCHAR,
                query_number INTEGER,
                line_count INTEGER,
                sql_text TEXT,
                features TEXT[],
                complexity_score INTEGER,
                has_cte BOOLEAN,
                has_temp_table BOOLEAN,
                has_join BOOLEAN,
                has_aggregation BOOLEAN,
                has_window_function BOOLEAN,
                has_subquery BOOLEAN,
                entities TEXT[]
            )
        """)

        # Create assessment report table (will be loaded from Excel)
        self.con.execute("""
            CREATE TABLE IF NOT EXISTS assessment_report (
                metric VARCHAR,
                value VARCHAR,
                category VARCHAR
            )
        """)

    def load_sql_queries(self) -> pd.DataFrame:
        """Load and analyze all Query*.sql files."""
        query_files = sorted(self.synapse_dir.glob("Query*.sql"))
        queries_data = []

        for query_file in query_files:
            with open(query_file, 'r') as f:
                sql_text = f.read()

            # Parse SQL to extract features
            features = self._analyze_sql_features(sql_text)

            query_number = int(query_file.stem.replace("Query", ""))
            line_count = len(sql_text.strip().split('\n'))

            # Extract source tables/entities
            entities = self._extract_entities(sql_text)

            queries_data.append({
                'query_file': query_file.name,
                'query_number': query_number,
                'line_count': line_count,
                'sql_text': sql_text,
                'features': features['features_list'],
                'complexity_score': features['complexity_score'],
                'has_cte': features['has_cte'],
                'has_temp_table': features['has_temp_table'],
                'has_join': features['has_join'],
                'has_aggregation': features['has_aggregation'],
                'has_window_function': features['has_window_function'],
                'has_subquery': features['has_subquery'],
                'entities': entities
            })

        # Insert into DuckDB
        df = pd.DataFrame(queries_data)
        self.con.execute("DELETE FROM query_metadata")
        self.con.execute("INSERT INTO query_metadata SELECT * FROM df")

        return df

    def _analyze_sql_features(self, sql_text: str) -> Dict[str, Any]:
        """Analyze SQL text for features and complexity."""
        sql_upper = sql_text.upper()
        features_list = []
        complexity_score = 1

        # Check for Common Table Expressions (WITH)
        has_cte = 'WITH' in sql_upper and 'AS (' in sql_upper
        if has_cte:
            features_list.append('CTE')
            complexity_score += 2

        # Check for temp tables
        has_temp_table = '#' in sql_text or 'CREATE TABLE #' in sql_upper or 'INTO #' in sql_upper
        if has_temp_table:
            features_list.append('Temp Table')
            complexity_score += 1

        # Check for joins
        join_keywords = ['JOIN', 'INNER JOIN', 'LEFT JOIN', 'RIGHT JOIN', 'FULL JOIN', 'CROSS JOIN']
        has_join = any(keyword in sql_upper for keyword in join_keywords)
        if has_join:
            features_list.append('JOIN')
            complexity_score += 2

        # Check for aggregations
        agg_keywords = ['SUM(', 'COUNT(', 'AVG(', 'MIN(', 'MAX(', 'GROUP BY']
        has_aggregation = any(keyword in sql_upper for keyword in agg_keywords)
        if has_aggregation:
            features_list.append('Aggregation')
            complexity_score += 1

        # Check for window functions
        window_keywords = ['OVER (', 'ROW_NUMBER(', 'RANK(', 'DENSE_RANK(', 'PARTITION BY']
        has_window_function = any(keyword in sql_upper for keyword in window_keywords)
        if has_window_function:
            features_list.append('Window Function')
            complexity_score += 2

        # Check for subqueries
        has_subquery = sql_upper.count('SELECT') > 1
        if has_subquery and not has_cte:
            features_list.append('Subquery')
            complexity_score += 1

        # Check for other features
        if 'CAST(' in sql_upper or 'CONVERT(' in sql_upper:
            features_list.append('Type Conversion')

        if 'GETDATE()' in sql_upper or 'DATEADD(' in sql_upper or 'DATEDIFF(' in sql_upper:
            features_list.append('Date Functions')

        if 'STRING_AGG(' in sql_upper or 'CONCAT(' in sql_upper:
            features_list.append('String Functions')

        if 'ISNULL(' in sql_upper or 'COALESCE(' in sql_upper:
            features_list.append('NULL Handling')

        if 'TOP' in sql_upper:
            features_list.append('TOP N')

        return {
            'features_list': features_list,
            'complexity_score': complexity_score,
            'has_cte': has_cte,
            'has_temp_table': has_temp_table,
            'has_join': has_join,
            'has_aggregation': has_aggregation,
            'has_window_function': has_window_function,
            'has_subquery': has_subquery
        }

    def _extract_entities(self, sql_text: str) -> List[str]:
        """Extract table/entity names from SQL query."""
        import re

        sql_upper = sql_text.upper()
        entities = []

        # Pattern to match table references after FROM and JOIN keywords
        # Matches patterns like: FROM dbo.TableName, FROM [schema].[table], JOIN TableName
        patterns = [
            r'FROM\s+(?:\[?(\w+)\]?\.)?\[?(\w+)\]?',
            r'JOIN\s+(?:\[?(\w+)\]?\.)?\[?(\w+)\]?',
            r'INTO\s+(?:#)?(?:\[?(\w+)\]?\.)?\[?(\w+)\]?'
        ]

        for pattern in patterns:
            matches = re.findall(pattern, sql_upper)
            for match in matches:
                # match is a tuple (schema, table) or just (table,)
                if isinstance(match, tuple):
                    # Get the last non-empty element (table name)
                    table = [m for m in match if m][-1] if match else None
                    if table and table not in ['SELECT', 'WHERE', 'GROUP', 'ORDER', 'AS']:
                        # Format as schema.table if schema exists
                        if len([m for m in match if m]) > 1:
                            schema = [m for m in match if m][0]
                            entities.append(f"{schema}.{table}")
                        else:
                            entities.append(table)

        return list(set(entities))  # Remove duplicates

    def load_excel_report(self, excel_file: str = "synapes_assessment_report.xlsx") -> pd.DataFrame:
        """Load the existing assessment report from Excel."""
        excel_path = self.synapse_dir / excel_file

        try:
            # Try to read all sheets
            xl_file = pd.ExcelFile(excel_path)
            all_data = {}

            for sheet_name in xl_file.sheet_names:
                df = pd.read_excel(excel_path, sheet_name=sheet_name)
                all_data[sheet_name] = df

            return all_data
        except Exception as e:
            print(f"Warning: Could not load Excel file: {e}")
            return {}

    def get_query_summary(self) -> pd.DataFrame:
        """Get summary statistics of queries."""
        return self.con.execute("""
            SELECT
                COUNT(*) as total_queries,
                AVG(line_count) as avg_lines,
                MAX(complexity_score) as max_complexity,
                AVG(complexity_score) as avg_complexity,
                SUM(CASE WHEN has_cte THEN 1 ELSE 0 END) as queries_with_cte,
                SUM(CASE WHEN has_join THEN 1 ELSE 0 END) as queries_with_join,
                SUM(CASE WHEN has_aggregation THEN 1 ELSE 0 END) as queries_with_agg,
                SUM(CASE WHEN has_temp_table THEN 1 ELSE 0 END) as queries_with_temp_tables
            FROM query_metadata
        """).df()

    def get_feature_distribution(self) -> pd.DataFrame:
        """Get distribution of SQL features across queries."""
        # Get all queries and explode features in pandas
        df = self.con.execute("SELECT features FROM query_metadata").df()

        # Flatten the features lists
        all_features = []
        for features_list in df['features']:
            if features_list is not None and len(features_list) > 0:
                all_features.extend(features_list)

        # Count occurrences
        if not all_features:
            return pd.DataFrame({'feature': [], 'count': []})

        feature_counts = pd.Series(all_features).value_counts().reset_index()
        feature_counts.columns = ['feature', 'count']

        return feature_counts

    def get_all_queries(self) -> pd.DataFrame:
        """Get all query metadata."""
        return self.con.execute("SELECT * FROM query_metadata ORDER BY query_number").df()

    def close(self):
        """Close the database connection."""
        self.con.close()
