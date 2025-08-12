import plotly.graph_objects as go
import pandas as pd

# Data for the architecture components with corrected colors per instructions
data = [
    {"component": "Producer", "type": "Data Source", "x": 1, "y": 3, "color": "#1FB8CD"},  # Blue
    {"component": "FastAPI Backend", "type": "API Server", "x": 3, "y": 2, "color": "#2E8B57"},  # Green
    {"component": "IsolationForest ML", "type": "ML Detector", "x": 5, "y": 2, "color": "#DB4545"},  # Red
    {"component": "SQLite Database", "type": "Database", "x": 3, "y": 1, "color": "#D2BA4C"},  # Orange
    {"component": "Remediator", "type": "Remediation", "x": 5, "y": 3, "color": "#944454"},  # Yellow-pink
    {"component": "React Dashboard", "type": "Frontend", "x": 1, "y": 1, "color": "#5D878F"},  # Purple-cyan
    {"component": "Kubernetes", "type": "Orchestration", "x": 5, "y": 1, "color": "#13343B"}  # Cyan-dark
]

df = pd.DataFrame(data)

# Create the figure
fig = go.Figure()

# Add rectangles for each component
for i, row in df.iterrows():
    # Add rectangle shape
    fig.add_shape(
        type="rect",
        x0=row['x']-0.35, y0=row['y']-0.2,
        x1=row['x']+0.35, y1=row['y']+0.2,
        fillcolor=row['color'],
        line=dict(color="white", width=2),
        layer="below"
    )
    
    # Add text label
    fig.add_trace(go.Scatter(
        x=[row['x']], 
        y=[row['y']], 
        mode='text',
        text=row['component'],
        textfont=dict(size=11, color='white', family="Arial Black"),
        showlegend=False,
        hovertemplate=f"<b>{row['component']}</b><br>Type: {row['type']}<extra></extra>",
        cliponaxis=False
    ))

# Add data flow arrows with better positioning
arrows = [
    # Producer to Backend - metrics flow
    {"x0": 1.35, "y0": 2.8, "x1": 2.65, "y1": 2.2, "label": "Metrics"},
    # Backend to ML - processing
    {"x0": 3.35, "y0": 2, "x1": 4.65, "y1": 2, "label": "Process"},
    # ML to Backend - anomaly alerts  
    {"x0": 4.65, "y0": 1.8, "x1": 3.35, "y1": 1.8, "label": "Alerts"},
    # Backend to Database - persistence
    {"x0": 3, "y0": 1.8, "x1": 3, "y1": 1.2, "label": "Store"},
    # Backend to Remediator - trigger remediation
    {"x0": 3.2, "y0": 2.2, "x1": 4.8, "y1": 2.8, "label": "Trigger"},
    # Remediator to Kubernetes - deploy fixes
    {"x0": 5, "y0": 2.8, "x1": 5, "y1": 1.2, "label": "Deploy"},
    # Backend to Dashboard - WebSocket alerts
    {"x0": 2.8, "y0": 1.8, "x1": 1.2, "y1": 1.2, "label": "WS Alerts"},
    # Dashboard to Backend - manual remediation
    {"x0": 1.2, "y0": 1.2, "x1": 2.8, "y1": 1.8, "label": "Manual"}
]

# Add arrows with labels
for i, arrow in enumerate(arrows):
    fig.add_annotation(
        x=arrow["x1"], y=arrow["y1"],
        ax=arrow["x0"], ay=arrow["y0"],
        xref="x", yref="y",
        axref="x", ayref="y",
        showarrow=True,
        arrowhead=2,
        arrowsize=1.2,
        arrowwidth=2,
        arrowcolor="#666666",
        text="",
        font=dict(size=9, color="#666666")
    )

# Add endpoint labels
endpoints = [
    {"x": 2.7, "y": 2.4, "text": "/ingest"},
    {"x": 2.7, "y": 2.3, "text": "/events"},
    {"x": 2.7, "y": 2.2, "text": "/remediate"},
    {"x": 2.7, "y": 2.1, "text": "/ws/alerts"}
]

for endpoint in endpoints:
    fig.add_trace(go.Scatter(
        x=[endpoint["x"]], y=[endpoint["y"]],
        mode='text',
        text=endpoint["text"],
        textfont=dict(size=8, color='#333333'),
        showlegend=False,
        cliponaxis=False
    ))

# Add legend manually using invisible traces
legend_items = [
    {"name": "Data Source", "color": "#1FB8CD"},
    {"name": "API Server", "color": "#2E8B57"},
    {"name": "ML Detector", "color": "#DB4545"},
    {"name": "Database", "color": "#D2BA4C"},
    {"name": "Frontend", "color": "#5D878F"}
]

for item in legend_items:
    fig.add_trace(go.Scatter(
        x=[None], y=[None],
        mode='markers',
        marker=dict(size=15, color=item["color"]),
        name=item["name"],
        showlegend=True
    ))

# Update layout
fig.update_layout(
    title="Self-Healing Anomaly Detection",
    showlegend=True,
    legend=dict(
        orientation='h', 
        yanchor='bottom', 
        y=1.05, 
        xanchor='center', 
        x=0.5
    ),
    plot_bgcolor='rgba(0,0,0,0)',
    paper_bgcolor='rgba(0,0,0,0)'
)

# Update axes
fig.update_xaxes(
    showgrid=False, 
    showticklabels=False, 
    zeroline=False,
    range=[0.4, 5.6],
    title=""
)

fig.update_yaxes(
    showgrid=False, 
    showticklabels=False, 
    zeroline=False,
    range=[0.4, 3.6],
    title=""
)

# Save the chart
fig.write_image("system_architecture.png")