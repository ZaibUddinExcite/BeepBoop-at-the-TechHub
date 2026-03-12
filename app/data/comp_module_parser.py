import json
from app.system.settings import RES_DIR, TEMP_DIR

"""
A module that takes saved JSON objects representing information about
COMP1300-COMP3228, and converts them into vector-embeddable Markdown.
"""

MODULE_DIR = RES_DIR / "comp_modules"

module_files = [file for file in MODULE_DIR.iterdir() if file.is_file()]

OUT_DIR = TEMP_DIR / "markdown-modules"

for file in module_files:
    final_str = ""
    code = ""
    
    # Parse the module into final_str
    with open(file, "r") as module:
        module_info = json.load(module)
        metadata = module_info["Metadata"]
        LOs = module_info["Learning Outcomes"]
        syllabus = module_info["Syllabus"]
        hours = module_info["Hours required"]

        # Save the code for file name
        code = metadata["Code"]

        # Only want credits to display if not 0
        credits = ""
        if metadata["Credits"]:
            credits = f"(Credits: {metadata["Credits"]}) "

        # Build markdown title
        title_str = f"# {metadata["Code"]} - {metadata["Title"]}  {credits}\n"
        
        # Build markdown list for hrs req.
        hours_str = f"## Hours Required:  \n"
        for (key, value) in hours.items():
            hours_str += f"- {key}: {value}  \n"
        
        # Build markdown list for each LO
        lo_str = f"## Learning Outcomes:  \n"
        for (LO_type, outcomes) in LOs.items():
            if outcomes:
                sublo_str = f"### {LO_type}:  \n"
                for outcome in outcomes:
                    sublo_str += f"{outcome}  \n"
            lo_str += sublo_str

        # Build markdown list for Syllabi
        syl_str = f"## Syllabus:  \n"
        for (topic, descriptions) in syllabus.items():
            subsyl_str = f"### {topic}:  \n"
            for desc in descriptions:
                subsyl_str += f"- {desc}  \n"
            syl_str += subsyl_str

        # Build entire string!
        final_str = "\n".join([title_str, lo_str, syl_str, hours_str])
    
    # Add final_str to a file
    with open(OUT_DIR / f"{code}.md", "w") as out_file:
        out_file.write(final_str)