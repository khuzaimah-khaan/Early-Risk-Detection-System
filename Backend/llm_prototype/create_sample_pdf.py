
import pymupdf


output_file = "sample_project.pdf"

document = pymupdf.open()


# PAGE 1
page = document.new_page()

page.insert_text(
    (72, 72),
    "Software Project Status Report",
    fontsize=18
)

page.insert_text(
    (72, 120),
    "1. Project Requirements",
    fontsize=14
)

page.insert_textbox(
    pymupdf.Rect(72, 145, 520, 250),
    "The client has not approved the remaining "
    "software requirements. The development team "
    "is waiting for further clarification.",
    fontsize=11
)


# PAGE 2
page = document.new_page()

page.insert_text(
    (72, 72),
    "2. Project Schedule",
    fontsize=14
)

page.insert_textbox(
    pymupdf.Rect(72, 100, 520, 220),
    "Database integration was planned for Week 4. "
    "The task is currently incomplete because "
    "the backend team is resolving technical issues.",
    fontsize=11
)


# PAGE 3
page = document.new_page()

page.insert_text(
    (72, 72),
    "3. Testing",
    fontsize=14
)

page.insert_textbox(
    pymupdf.Rect(72, 100, 520, 220),
    "The testing schedule has not been finalised. "
    "The project manager expects the testing "
    "arrangements to be discussed during the next "
    "team meeting.",
    fontsize=11
)


document.save(output_file)
document.close()

print("Sample PDF created:", output_file)
