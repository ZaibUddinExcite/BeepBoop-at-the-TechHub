import pandas as pd
from math import isnan
from app.system.settings import TEMP_DIR

filename = "org"

in_dir = TEMP_DIR / f"{filename}.xlsx"
out_dir = TEMP_DIR / "markdown-ods" / f"{filename}.md"

read_file = pd.read_excel(in_dir)
df = pd.DataFrame(read_file)
df = df[df["title"].notna()].reset_index()
#print(df)

descriptions = []
title = "# University Organisations \n"
subti = ("The following list describes pages linking to university faculty and schools, as "
         "detailed by the University of Southampton's Open Data Service.  \n")

descriptions.extend([title, subti])

for (index, row) in df.iterrows():
    fac_name = row["title"]
    page = str(row["homepage"])

    full_info = f"- The organisation {fac_name} "
    
    if page != "nan":
        full_info += f"has a homepage found at {page}."
    else:
        full_info += f"has no known homepage. "
    full_info += "  \n"

    descriptions.append(full_info)


full_text = "\n".join(descriptions)

with open(out_dir, "w") as orgs:
    orgs.write(full_text)


    
    




