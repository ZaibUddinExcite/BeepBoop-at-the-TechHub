import pandas as pd
from math import isnan
from app.system.settings import TEMP_DIR

filename = "facilities"

in_dir = TEMP_DIR / f"{filename}.xlsx"
out_dir = TEMP_DIR / "markdown-ods" / f"{filename}.md"

read_file = pd.read_excel(in_dir)
df = pd.DataFrame(read_file)
df = df[df["Facility ID"].notna()].reset_index()
#print(df)

descriptions = []
title = "# University Facilities and Equipment \n"
subti = ("The following list describes all facilities with equipment operating in the university, as "
         "detailed by the University of Southampton's Open Data Service.  \n")

descriptions.extend([title, subti])

for (index, row) in df.iterrows():
    fac_name = row["Facility Name"]
    build_no = row["Building Number"]
    build_name = row["Building Name"]
    site = row["Site Name"]
    contact_name = row["Contact Name"]
    contact_no = row["Contact Phone"]
    desc = row["Description"]

    id = f"## {fac_name}  \n"

    full_info = ""
    if not isnan(build_no):
        full_info += f"Found at Building {int(build_no)} ({build_name}, at {site}). "
    if contact_name.strip() != "to be assigned, Dummy":
        phone = ("+" + str(contact_no)[0:2] + " " 
                 + str(contact_no)[2:6] + " " + 
                 str(contact_no)[6:12])
        full_info += f"Contact: {contact_name}, on {phone}. "
    if full_info: 
        full_info += "  \n"
    if desc.strip() != "[Await description]":
        full_info += desc
    full_info += "  \n"

    descriptions.append("\n".join([id, full_info]))


full_text = "\n".join(descriptions)

with open(out_dir, "w") as facilities:
    facilities.write(full_text)


    
    




