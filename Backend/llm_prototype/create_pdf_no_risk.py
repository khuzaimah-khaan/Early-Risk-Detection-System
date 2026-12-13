
import pymupdf
from pathlib import Path

output_file = Path("no_risk_project.pdf")

document = pymupdf.open()
page = document.new_page(width=595, height=842)

content = """
Software Project Status Report

1. Project Requirements

All software requirements have been reviewed and approved
by the client. The requirements document is finalised.

2. Project Schedule

Development activities are progressing according to the
approved project schedule. All planned tasks for Week 4
have been completed on time.

3. Testing

System testing has been completed successfully.
All planned test cases passed. The testing team has
submitted its final testing report.

4. Project Status

The project is progressing according to the approved
scope, schedule and quality objectives.
"""

page.insert_textbox(
    pymupdf.Rect(50, 50, 545, 790),
    content,
    fontsize=12,
    fontname="helv",
    lineheight=1.5
)

document.save(output_file)
document.close()

print(f"PDF created successfully: {output_file}")
