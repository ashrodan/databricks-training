"""Streamlit app for Synapse SQL Assessment with enhanced visualizations."""

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from pathlib import Path
import networkx as nx
from data_loader import SynapseDataLoader

# Page config
st.set_page_config(
    page_title="Synapse Assessment Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Detect dark mode
def get_plotly_template():
    """Get Plotly template based on Streamlit theme."""
    # Streamlit doesn't expose theme directly, so we'll provide both templates
    # and let users choose, or default to plotly_dark for better contrast
    return "plotly_dark"

# Custom CSS
st.markdown("""
    <style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        margin-bottom: 1rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1.5rem;
        border-radius: 0.5rem;
        border-left: 4px solid #1f77b4;
    }
    .sql-code {
        background-color: #f8f9fa;
        padding: 1rem;
        border-radius: 0.5rem;
        font-family: 'Courier New', monospace;
        font-size: 0.9rem;
    }
    </style>
""", unsafe_allow_html=True)


@st.cache_resource
def load_data():
    """Load data using DuckDB loader."""
    synapse_dir = Path(__file__).parent
    loader = SynapseDataLoader(synapse_dir)

    # Load SQL queries
    queries_df = loader.load_sql_queries()

    # Load Excel report if available
    excel_data = loader.load_excel_report()

    # Get summary statistics
    summary_df = loader.get_query_summary()
    feature_dist = loader.get_feature_distribution()

    return {
        'loader': loader,
        'queries': queries_df,
        'excel_data': excel_data,
        'summary': summary_df,
        'features': feature_dist
    }


def main():
    # Load data
    data = load_data()

    # Sidebar navigation
    st.sidebar.markdown("## 📊 Navigation")
    page = st.sidebar.radio(
        "Select Page",
        ["Overview", "Query Analysis", "SQL Features", "Network Graph", "Code Viewer", "Excel Report"]
    )

    st.sidebar.markdown("---")
    st.sidebar.markdown("### About")
    st.sidebar.info(
        "Enhanced Synapse Assessment Dashboard\n\n"
        "Analyzes SQL queries and provides insights for Databricks migration."
    )

    # Render selected page
    if page == "Overview":
        show_overview(data)
    elif page == "Query Analysis":
        show_query_analysis(data)
    elif page == "SQL Features":
        show_features(data)
    elif page == "Network Graph":
        show_network_graph(data)
    elif page == "Code Viewer":
        show_code_viewer(data)
    elif page == "Excel Report":
        show_excel_report(data)


def show_overview(data):
    """Display overview dashboard."""
    st.markdown('<p class="main-header">📊 Synapse Assessment Overview</p>', unsafe_allow_html=True)

    summary = data['summary'].iloc[0]

    # Top metrics
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Total Queries", int(summary['total_queries']))

    with col2:
        st.metric("Avg Complexity", f"{summary['avg_complexity']:.1f}")

    with col3:
        st.metric("Avg Lines/Query", f"{summary['avg_lines']:.0f}")

    with col4:
        st.metric("Max Complexity", int(summary['max_complexity']))

    st.markdown("---")

    # Feature usage overview
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Feature Adoption")

        feature_metrics = pd.DataFrame({
            'Feature': ['CTEs', 'JOINs', 'Aggregations', 'Temp Tables'],
            'Count': [
                int(summary['queries_with_cte']),
                int(summary['queries_with_join']),
                int(summary['queries_with_agg']),
                int(summary['queries_with_temp_tables'])
            ]
        })

        fig = px.bar(
            feature_metrics,
            x='Feature',
            y='Count',
            title='SQL Feature Usage Across Queries',
            color='Count',
            color_continuous_scale='Blues',
            template=get_plotly_template()
        )
        fig.update_layout(showlegend=False)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("Complexity Distribution")

        queries_df = data['queries']

        fig = px.histogram(
            queries_df,
            x='complexity_score',
            nbins=10,
            title='Query Complexity Score Distribution',
            labels={'complexity_score': 'Complexity Score', 'count': 'Number of Queries'},
            color_discrete_sequence=['#1f77b4'],
            template=get_plotly_template()
        )
        st.plotly_chart(fig, use_container_width=True)

    # Feature heatmap
    st.markdown("---")
    st.subheader("Query Feature Matrix")

    # Create feature matrix
    queries_df = data['queries'].copy()
    feature_cols = ['has_cte', 'has_temp_table', 'has_join', 'has_aggregation',
                   'has_window_function', 'has_subquery']

    # Convert boolean to int for heatmap
    heatmap_data = queries_df[feature_cols].astype(int)
    heatmap_data.index = queries_df['query_file']

    # Rename columns for display
    heatmap_data.columns = ['CTE', 'Temp Table', 'JOIN', 'Aggregation', 'Window Fn', 'Subquery']

    fig = px.imshow(
        heatmap_data.T,
        labels=dict(x="Query File", y="Feature", color="Used"),
        x=heatmap_data.index,
        y=heatmap_data.columns,
        color_continuous_scale='Blues',
        aspect='auto',
        template=get_plotly_template()
    )
    fig.update_xaxes(side="bottom")
    st.plotly_chart(fig, use_container_width=True)


def show_query_analysis(data):
    """Display detailed query analysis."""
    st.markdown('<p class="main-header">🔍 Query Analysis</p>', unsafe_allow_html=True)

    queries_df = data['queries'].copy()

    # Filters
    st.subheader("Filters")
    col1, col2, col3 = st.columns(3)

    with col1:
        min_complexity = st.slider("Min Complexity", 1, 10, 1)

    with col2:
        max_complexity = st.slider("Max Complexity", 1, 10, 10)

    with col3:
        feature_filter = st.multiselect(
            "Features",
            ['CTE', 'JOIN', 'Aggregation', 'Temp Table', 'Window Function', 'Subquery'],
            default=[]
        )

    # Apply filters
    filtered_df = queries_df[
        (queries_df['complexity_score'] >= min_complexity) &
        (queries_df['complexity_score'] <= max_complexity)
    ]

    if feature_filter:
        feature_map = {
            'CTE': 'has_cte',
            'JOIN': 'has_join',
            'Aggregation': 'has_aggregation',
            'Temp Table': 'has_temp_table',
            'Window Function': 'has_window_function',
            'Subquery': 'has_subquery'
        }
        for feature in feature_filter:
            filtered_df = filtered_df[filtered_df[feature_map[feature]] == True]

    st.markdown(f"**Showing {len(filtered_df)} of {len(queries_df)} queries**")

    # Display table
    display_df = filtered_df[['query_file', 'line_count', 'complexity_score', 'features']].copy()
    display_df['features'] = display_df['features'].apply(lambda x: ', '.join(x) if x else 'None')

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "query_file": "Query File",
            "line_count": "Lines",
            "complexity_score": "Complexity",
            "features": "Features"
        }
    )

    # Complexity vs Lines scatter
    st.markdown("---")
    st.subheader("Complexity vs Lines of Code")

    fig = px.scatter(
        filtered_df,
        x='line_count',
        y='complexity_score',
        hover_data=['query_file'],
        labels={'line_count': 'Lines of Code', 'complexity_score': 'Complexity Score'},
        color='complexity_score',
        size='line_count',
        color_continuous_scale='Viridis',
        template=get_plotly_template()
    )
    st.plotly_chart(fig, use_container_width=True)


def show_features(data):
    """Display SQL feature distribution and analysis."""
    st.markdown('<p class="main-header">🎯 SQL Features Analysis</p>', unsafe_allow_html=True)

    features_df = data['features']

    col1, col2 = st.columns(2)

    with col1:
        # Feature bar chart
        fig = px.bar(
            features_df,
            x='feature',
            y='count',
            title='Feature Usage Frequency',
            labels={'feature': 'SQL Feature', 'count': 'Usage Count'},
            color='count',
            color_continuous_scale='Teal',
            template=get_plotly_template()
        )
        fig.update_layout(showlegend=False, xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        # Feature pie chart
        fig = px.pie(
            features_df,
            values='count',
            names='feature',
            title='Feature Distribution',
            hole=0.4,
            template=get_plotly_template()
        )
        st.plotly_chart(fig, use_container_width=True)

    # Databricks compatibility insights
    st.markdown("---")
    st.subheader("Databricks Migration Insights")

    col1, col2, col3 = st.columns(3)

    queries_df = data['queries']

    with col1:
        cte_pct = (queries_df['has_cte'].sum() / len(queries_df)) * 100
        st.metric(
            "CTE Usage",
            f"{cte_pct:.0f}%",
            delta="✅ Fully Compatible",
            delta_color="normal"
        )

    with col2:
        temp_table_pct = (queries_df['has_temp_table'].sum() / len(queries_df)) * 100
        st.metric(
            "Temp Tables",
            f"{temp_table_pct:.0f}%",
            delta="⚠️ Needs Review",
            delta_color="off"
        )

    with col3:
        window_pct = (queries_df['has_window_function'].sum() / len(queries_df)) * 100
        st.metric(
            "Window Functions",
            f"{window_pct:.0f}%",
            delta="✅ Fully Compatible",
            delta_color="normal"
        )

    st.info(
        "**Migration Notes:**\n"
        "- CTEs and Window Functions: Fully supported in Databricks SQL\n"
        "- Temp Tables: Use TEMPORARY VIEW or temp tables with TEMP keyword\n"
        "- GETDATE(): Replace with CURRENT_TIMESTAMP or NOW()\n"
        "- STRING_AGG: Use COLLECT_LIST + ARRAY_JOIN in Databricks"
    )


def show_code_viewer(data):
    """Display SQL code with syntax highlighting."""
    st.markdown('<p class="main-header">💻 Code Viewer</p>', unsafe_allow_html=True)

    queries_df = data['queries']

    # Query selector
    query_file = st.selectbox(
        "Select Query",
        queries_df['query_file'].tolist()
    )

    query_row = queries_df[queries_df['query_file'] == query_file].iloc[0]

    # Display metadata
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Lines", query_row['line_count'])
    with col2:
        st.metric("Complexity", query_row['complexity_score'])
    with col3:
        features_str = ', '.join(query_row['features']) if query_row['features'] else 'None'
        st.write(f"**Features:** {features_str}")
    with col4:
        # Complexity indicator
        if query_row['complexity_score'] <= 3:
            st.success("Low Complexity")
        elif query_row['complexity_score'] <= 6:
            st.warning("Medium Complexity")
        else:
            st.error("High Complexity")

    # Display SQL code
    st.markdown("---")
    st.subheader("SQL Code")
    st.code(query_row['sql_text'], language='sql')

    # Feature flags
    st.markdown("---")
    st.subheader("Feature Flags")

    feature_flags = {
        '✅ CTE (WITH)': query_row['has_cte'],
        '✅ Temp Tables': query_row['has_temp_table'],
        '✅ JOINs': query_row['has_join'],
        '✅ Aggregation': query_row['has_aggregation'],
        '✅ Window Functions': query_row['has_window_function'],
        '✅ Subqueries': query_row['has_subquery']
    }

    cols = st.columns(3)
    for idx, (feature, has_feature) in enumerate(feature_flags.items()):
        with cols[idx % 3]:
            if has_feature:
                st.success(feature)
            else:
                st.text(feature.replace('✅', '⬜'))


def show_network_graph(data):
    """Display network graph showing query relationships and feature connections."""
    st.markdown('<p class="main-header">🕸️ Query Network Graph</p>', unsafe_allow_html=True)

    queries_df = data['queries']

    # Debug: Check if entities column exists
    if 'entities' not in queries_df.columns:
        st.warning("⚠️ Entity data not found. The cache may need to be cleared. Click 'C' to clear cache and reload.")
        st.info("Entities column is missing from the data. Please refresh the page or clear Streamlit cache.")

    # Toggle for analysis type
    col1, col2 = st.columns([3, 1])
    with col1:
        analysis_type = st.radio(
            "Analysis Type",
            ["Features", "Entities (Tables)", "Both"],
            horizontal=True,
            help="Toggle between SQL features, source tables/entities, or both"
        )
    with col2:
        show_labels = st.checkbox("Show Labels", value=True)

    # Debug expander
    with st.expander("🔍 Debug: View Entity Data"):
        for _, row in queries_df.iterrows():
            entities = row.get('entities', [])
            st.write(f"**{row['query_file']}**: {entities if entities else 'No entities found'}")

    # Create network graph
    G = nx.Graph()

    # Add query nodes
    for _, row in queries_df.iterrows():
        query_id = row['query_file'].replace('.sql', '')
        G.add_node(
            query_id,
            node_type='query',
            complexity=row['complexity_score'],
            lines=row['line_count']
        )

        # Add feature nodes and connections
        if analysis_type in ["Features", "Both"]:
            if row['features'] is not None and len(row['features']) > 0:
                for feature in row['features']:
                    if not G.has_node(feature):
                        G.add_node(feature, node_type='feature')
                    G.add_edge(query_id, feature)

        # Add entity nodes and connections
        if analysis_type in ["Entities (Tables)", "Both"]:
            if 'entities' in row and row['entities'] is not None and len(row['entities']) > 0:
                for entity in row['entities']:
                    if not G.has_node(entity):
                        G.add_node(entity, node_type='entity')
                    G.add_edge(query_id, entity)

    # Get positions using spring layout
    pos = nx.spring_layout(G, k=0.5, iterations=50, seed=42)

    # Separate nodes by type
    query_nodes = [n for n, d in G.nodes(data=True) if d.get('node_type') == 'query']
    feature_nodes = [n for n, d in G.nodes(data=True) if d.get('node_type') == 'feature']
    entity_nodes = [n for n, d in G.nodes(data=True) if d.get('node_type') == 'entity']

    # Create edge traces
    edge_x = []
    edge_y = []
    for edge in G.edges():
        x0, y0 = pos[edge[0]]
        x1, y1 = pos[edge[1]]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])

    edge_trace = go.Scatter(
        x=edge_x, y=edge_y,
        line=dict(width=0.5, color='#888'),
        hoverinfo='none',
        mode='lines',
        name='Connections'
    )

    # Create query node trace
    query_x = [pos[node][0] for node in query_nodes]
    query_y = [pos[node][1] for node in query_nodes]
    query_text = [f"{node}<br>Complexity: {G.nodes[node]['complexity']}<br>Lines: {G.nodes[node]['lines']}"
                  for node in query_nodes]
    query_complexity = [G.nodes[node]['complexity'] for node in query_nodes]

    query_trace = go.Scatter(
        x=query_x, y=query_y,
        mode='markers+text' if show_labels else 'markers',
        name='Queries',
        text=[node.replace('Query', 'Q') for node in query_nodes] if show_labels else None,
        textposition="top center",
        hovertext=query_text,
        hoverinfo='text',
        marker=dict(
            size=[c * 5 + 10 for c in query_complexity],
            color=query_complexity,
            colorscale='Viridis',
            showscale=True,
            colorbar=dict(
                title="Complexity",
                thickness=15,
                len=0.5,
                x=1.1
            ),
            line=dict(width=2, color='white')
        )
    )

    traces = [edge_trace, query_trace]

    # Create feature node trace
    if feature_nodes:
        feature_x = [pos[node][0] for node in feature_nodes]
        feature_y = [pos[node][1] for node in feature_nodes]

        feature_trace = go.Scatter(
            x=feature_x, y=feature_y,
            mode='markers+text' if show_labels else 'markers',
            name='Features',
            text=feature_nodes if show_labels else None,
            textposition="bottom center",
            textfont=dict(size=9),
            hovertext=[f"Feature: {node}<br>Used by {G.degree(node)} queries" for node in feature_nodes],
            hoverinfo='text',
            marker=dict(
                size=15,
                color='#ff7f0e',
                symbol='square',
                line=dict(width=2, color='white')
            )
        )
        traces.append(feature_trace)

    # Create entity node trace
    if entity_nodes:
        entity_x = [pos[node][0] for node in entity_nodes]
        entity_y = [pos[node][1] for node in entity_nodes]

        entity_trace = go.Scatter(
            x=entity_x, y=entity_y,
            mode='markers+text' if show_labels else 'markers',
            name='Entities (Tables)',
            text=entity_nodes if show_labels else None,
            textposition="bottom center",
            textfont=dict(size=9),
            hovertext=[f"Table: {node}<br>Used by {G.degree(node)} queries" for node in entity_nodes],
            hoverinfo='text',
            marker=dict(
                size=15,
                color='#2ca02c',
                symbol='diamond',
                line=dict(width=2, color='white')
            )
        )
        traces.append(entity_trace)

    # Determine title based on analysis type
    if analysis_type == "Features":
        title_text = 'Query-Feature Relationship Network'
    elif analysis_type == "Entities (Tables)":
        title_text = 'Query-Entity (Table) Relationship Network'
    else:
        title_text = 'Query-Feature-Entity Network'

    # Create figure with dark mode support
    fig = go.Figure(
        data=traces,
        layout=go.Layout(
            title=dict(text=title_text, font=dict(size=16)),
            showlegend=True,
            hovermode='closest',
            margin=dict(b=20, l=5, r=5, t=40),
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            height=700,
            template=get_plotly_template()
        )
    )

    st.plotly_chart(fig, use_container_width=True)

    # Network statistics
    st.markdown("---")
    st.subheader("Network Statistics")

    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        st.metric("Total Nodes", len(G.nodes()))

    with col2:
        st.metric("Query Nodes", len(query_nodes))

    with col3:
        st.metric("Feature Nodes", len(feature_nodes))

    with col4:
        st.metric("Entity Nodes", len(entity_nodes))

    with col5:
        st.metric("Connections", len(G.edges()))

    # Most connected items
    st.markdown("---")

    if feature_nodes and entity_nodes:
        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Most Used Features")
            feature_usage = [(node, G.degree(node)) for node in feature_nodes]
            feature_usage.sort(key=lambda x: x[1], reverse=True)
            feature_df = pd.DataFrame(feature_usage, columns=['Feature', 'Query Count'])
            st.dataframe(feature_df, use_container_width=True, hide_index=True)

        with col2:
            st.subheader("Most Used Entities (Tables)")
            entity_usage = [(node, G.degree(node)) for node in entity_nodes]
            entity_usage.sort(key=lambda x: x[1], reverse=True)
            entity_df = pd.DataFrame(entity_usage, columns=['Entity', 'Query Count'])
            st.dataframe(entity_df, use_container_width=True, hide_index=True)
    elif feature_nodes:
        st.subheader("Most Used Features")
        feature_usage = [(node, G.degree(node)) for node in feature_nodes]
        feature_usage.sort(key=lambda x: x[1], reverse=True)
        feature_df = pd.DataFrame(feature_usage, columns=['Feature', 'Query Count'])
        st.dataframe(feature_df, use_container_width=True, hide_index=True)
    elif entity_nodes:
        st.subheader("Most Used Entities (Tables)")
        entity_usage = [(node, G.degree(node)) for node in entity_nodes]
        entity_usage.sort(key=lambda x: x[1], reverse=True)
        entity_df = pd.DataFrame(entity_usage, columns=['Entity', 'Query Count'])
        st.dataframe(entity_df, use_container_width=True, hide_index=True)


def show_excel_report(data):
    """Display data from the original Excel report."""
    st.markdown('<p class="main-header">📄 Original Assessment Report</p>', unsafe_allow_html=True)

    excel_data = data['excel_data']

    if not excel_data:
        st.warning("Excel report could not be loaded. This may be a binary file format issue.")
        st.info("The enhanced dashboard provides comprehensive query analysis independent of the Excel report.")
        return

    st.info(f"Found {len(excel_data)} sheet(s) in the Excel report")

    # Display each sheet
    for sheet_name, df in excel_data.items():
        st.subheader(f"Sheet: {sheet_name}")
        st.dataframe(df, use_container_width=True)
        st.markdown("---")


if __name__ == "__main__":
    main()
