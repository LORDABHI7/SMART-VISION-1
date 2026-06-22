from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
import base64
import io
import os
from datetime import datetime

def generate_pdf_report(metadata, results, calibration_points, chart_images=None):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=54,
        leftMargin=54,
        topMargin=54,
        bottomMargin=54
    )
    
    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        textColor=colors.HexColor('#0F172A'),
        spaceAfter=15,
        alignment=0
    )
    
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        textColor=colors.HexColor('#64748B'),
        spaceAfter=25
    )
    
    h2_style = ParagraphStyle(
        'SectionHeader',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=14,
        textColor=colors.HexColor('#1E3A8A'),
        spaceBefore=15,
        spaceAfter=10,
        keepWithNext=True
    )
    
    body_style = ParagraphStyle(
        'BodyText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        textColor=colors.HexColor('#334155'),
        leading=14
    )
    
    bold_body_style = ParagraphStyle(
        'BoldBodyText',
        parent=body_style,
        fontName='Helvetica-Bold'
    )
    
    table_text_style = ParagraphStyle(
        'TableText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=11
    )
    
    story = []
    
    story.append(Paragraph("Smart Vision Flow Rate Analyzer", title_style))
    story.append(Paragraph(f"Scientific Measurement Report &bull; Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", subtitle_style))
    story.append(Spacer(1, 10))
    
    summary_data = [
        [
            Paragraph("<b>Measurement Parameter</b>", bold_body_style),
            Paragraph("<b>Value</b>", bold_body_style),
            Paragraph("<b>Calibration & Video Info</b>", bold_body_style),
            Paragraph("<b>Value</b>", bold_body_style)
        ],
        [
            Paragraph("Flow Rate (LPM)", body_style),
            Paragraph(f"<b>{results['flow_rate_lpm']:.4f} LPM</b>", body_style),
            Paragraph("Video File", body_style),
            Paragraph(metadata.get('filename', 'N/A'), body_style)
        ],
        [
            Paragraph("Flow Rate (mL/s)", body_style),
            Paragraph(f"{results['flow_rate_ml_s']:.2f} mL/s", body_style),
            Paragraph("Video Resolution", body_style),
            Paragraph(f"{metadata.get('width', 0)} x {metadata.get('height', 0)} px", body_style)
        ],
        [
            Paragraph("Confidence Score (R²)", body_style),
            Paragraph(f"<b>{results['r_squared']:.4f}</b>", body_style),
            Paragraph("Video Duration", body_style),
            Paragraph(f"{metadata.get('duration', 0.0):.2f} seconds", body_style)
        ],
        [
            Paragraph("Calibration Markers", body_style),
            Paragraph(f"{len(calibration_points)} marks", body_style),
            Paragraph("Frame Rate", body_style),
            Paragraph(f"{metadata.get('fps', 0.0):.2f} FPS", body_style)
        ]
    ]
    
    summary_table = Table(summary_data, colWidths=[1.7*inch, 1.3*inch, 2.0*inch, 1.8*inch])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F8FAFC')),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('PADDING', (0, 0), (-1, -1), 6),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    story.append(summary_table)
    story.append(Spacer(1, 20))
    
    story.append(Paragraph("Calibration Settings", h2_style))
    cal_data = [
        [
            Paragraph("<b>Point Index</b>", bold_body_style),
            Paragraph("<b>Pixel Y Coordinate (px)</b>", bold_body_style),
            Paragraph("<b>Target Volume (mL)</b>", bold_body_style)
        ]
    ]
    for idx, pt in enumerate(calibration_points):
        cal_data.append([
            Paragraph(str(idx + 1), table_text_style),
            Paragraph(f"{pt['y']} px", table_text_style),
            Paragraph(f"{pt['volume']} mL", table_text_style)
        ])
        
    cal_table = Table(cal_data, colWidths=[1.5*inch, 2.5*inch, 2.8*inch])
    cal_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F1F5F9')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('PADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(cal_table)
    story.append(Spacer(1, 20))
    
    if "bubbles" in results and results["bubbles"]:
        story.append(Paragraph("Tracked Bubbles Performance", h2_style))
        bubble_data = [
            [
                Paragraph("<b>Bubble ID</b>", bold_body_style),
                Paragraph("<b>Flow Rate (LPM)</b>", bold_body_style),
                Paragraph("<b>Flow Rate (mL/s)</b>", bold_body_style),
                Paragraph("<b>Confidence (R²)</b>", bold_body_style),
                Paragraph("<b>Time Span</b>", bold_body_style)
            ]
        ]
        for b in results["bubbles"]:
            bubble_data.append([
                Paragraph(f"Bubble #{b['id']}", table_text_style),
                Paragraph(f"{b['flow_rate_lpm']:.4f} LPM", table_text_style),
                Paragraph(f"{b['flow_rate_ml_s']:.2f} mL/s", table_text_style),
                Paragraph(f"{b['r_squared']:.4f}", table_text_style),
                Paragraph(f"{b['start_time']}s - {b['end_time']}s", table_text_style)
            ])
            
        bubble_table = Table(bubble_data, colWidths=[1.2*inch, 1.4*inch, 1.4*inch, 1.2*inch, 1.6*inch])
        bubble_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F1F5F9')),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        story.append(bubble_table)
        story.append(Spacer(1, 20))
    
    if chart_images:
        story.append(Paragraph("Data Visualization & Fitting", h2_style))
        chart_elements = []
        for chart_name, b64_str in chart_images.items():
            if not b64_str:
                continue
            try:
                if ',' in b64_str:
                    b64_str = b64_str.split(',')[1]
                
                img_data = base64.b64decode(b64_str)
                img_stream = io.BytesIO(img_data)
                
                img = Image(img_stream, width=4.5*inch, height=2.5*inch)
                chart_elements.append(img)
                chart_elements.append(Spacer(1, 10))
            except Exception as e:
                chart_elements.append(Paragraph(f"Error rendering chart '{chart_name}': {str(e)}", body_style))
        
        if len(chart_elements) > 0:
            story.append(KeepTogether(chart_elements))
            
    story.append(Spacer(1, 15))
    story.append(Paragraph("Methodology Notes", h2_style))
    notes_text = (
        "The flow rate was calculated by continuously tracking the liquid-gas interface (soap bubble) "
        "along the calibration tube. Frame differencing was applied to isolate the moving bubble, "
        "followed by contour filtering to determine the bubble centroid in each frame. A linear regression model "
        "was fit on the volume vs. time data points to compute the average velocity (slope). "
        "The confidence score (R²) indicates the linearity of the bubble's ascent. "
        "An R² value above 0.95 indicates laminar flow and stable bubble tracking."
    )
    story.append(Paragraph(notes_text, body_style))
    
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()
