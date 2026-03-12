import pandas as pd
from math import isnan
from app.system.settings import TEMP_DIR

filename = "amenities"

in_dir = TEMP_DIR / f"{filename}.xlsx"
out_dir = TEMP_DIR / "markdown-ods" / f"{filename}.md"

read_file = pd.read_excel(in_dir)
df = pd.DataFrame(read_file)
df = df[df["Point of Service ID"].notna()].reset_index()
#print(df)

descriptions = []
title = "# Local Amenities  \n"
subti = ("The following list describes all local amenities and services, as "
         "detailed by the University of Southampton's Open Data Service.  \n")

descriptions.extend([title, subti])

for (index, row) in df.iterrows():
    pos_name = row["Point of Service Name"]
    pos_id = row["Point of Service ID"]
    site_name = row["Site Name"]
    lat = row["Latitude"]
    long = row["Longitude"]
    info_page = row["Information Page"]

    print(f"{pos_name}, {pos_id}, {site_name}, {lat}, {long}")

    id_sentence = f"## {pos_id}  \n"

    full_string = ""
    if pos_name != "nan":
        full_string += f"{pos_name}. "
    if site_name != "nan":
        full_string += f"Located at {site_name}. "
    if not isnan(lat):
        full_string += f"Latitude, {lat}; Longitude, {long}. "
    if info_page != "nan":
        full_string += f"Further information can be found at: {info_page}. "
    full_string += "  \n"
    
    descriptions.append("\n".join([id_sentence, full_string]))

full_text = "\n".join(descriptions)

with open(out_dir, "w") as amenities:
    amenities.write(full_text)


    
    




