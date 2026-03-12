from bs4 import BeautifulSoup
from bs4.element import Tag
from app.system.settings import TEMP_DIR
from markdownify import markdownify as md
from markdownify import MarkdownConverter

import re

"""
A module for the purpose of converting HTML files from the iSolutions KB
into markdown, to be chunked and added into the vector database.
"""


def filter_tag(tag: Tag):
    """
    Returns true if the BS4 Tag is of the type we wish to keep (content),
    and false if otherwise.
    """
    headers = ["h1", "h2", "h3", "h4"]
    texts = ["p"]
    lists = ["ol", "ul"]
    if tag.name in headers:
        return True
    
    if tag.name in texts:
        for child in tag.find_all("a"):
            if child.has_attr("href"):
                if "#top" in child["href"]:
                    return False
        return True
    
    if tag.name in lists:
        if tag.has_attr("class"):
            return False
        
        for child in tag.find_all("a"):
            if child.has_attr("href"):
                if "mcetoc" in child["href"]:
                    return False
                
        return True
    
    return False


def format_tag_to_string(tag: Tag, string: str) -> str:
    """
    Takes an individual BS4 tag and converts it into
    human-readable, markdown format.
    """
    match tag.name:
        case "h1":
            return "# " + "".join(tag.find_all(string=True)) + "  \n"
        
        case "h2":
            return "## " + "".join(tag.find_all(string=True)) + "  \n"
        
        case "h3":
            return "### " + "".join(tag.find_all(string=True)) + "  \n"
        
        case "h4":
            return "#### " + "".join(tag.find_all(string=True)) + "  \n"
        
        case "p":
            """
            In paragraph tag:
            Loop over every child
            See if it is text, or line break
            add
            """
            para = ""
            if tag.find_all("img"):
                return " [image]"
            else:
                return "".join(tag.find_all(string=True)) + "  \n"
        
        case "li":
            return "".join(tag.find_all(string=True)) + "  \n"
        
        case "ul":
            list_str = ""
            for child in tag.find_all(recursive=False):
                list_str += "- " + format_tag_to_string(child, string) + "  \n"
            return list_str
        
        case "ol":
            list_str = "\n"
            for index, child in enumerate(tag.find_all(recursive=False), start=1):
                list_str += f" {index}. " + format_tag_to_string(child, string) + "  \n"
            return list_str
    return " "


def format_tags_to_string(tags: list[Tag]) -> str:
    """
    Takes a list of (filtered) BS4 tags and converts them
    into a string representation of markdown.
    """
    string = ""
    for tag in tags:
        converter = MarkdownConverter(heading_style="ATX")
        text = converter.convert_soup(tag)
        string += text

    four_asterisks_re = r"\*\*\*\*"
    bold_space_re = r"(\*\*(.*?)\*\*)([A-Za-z0-9])"
    newline_re = r"(\n\s*){2,}"
    remove_footer_re = re.compile(r"Copy article URL to clipboard((.|\n)*?)Most Useful",
                                  re.MULTILINE)

    string = re.sub(four_asterisks_re, 
                    "", string) # Remove unnecessary double bolds
    string = re.sub(bold_space_re, 
                    r"\1 \3", string) # Bolds need a space after to work
    string = re.sub(newline_re, 
                    r"\n\n", string) # Normalises newlines
    string = re.sub(remove_footer_re, 
                    "", string) # Removes shared end text
    string = string.strip() # Remove unnecessary whitespace
    
    return string


def html_to_markdown(uri: str) -> str:
    """
    Formats a downloaded HTML file into a single markdown string.
    """
    source = ""

    with open(uri, "r", encoding="utf-8") as HTMLFile:
        source = HTMLFile.read()
    
    soup = BeautifulSoup(source, "html.parser")
    texts = soup.find("body").find_all(filter_tag)

    text = format_tags_to_string(texts)
    return text


def convert_all_html():
    """
    Uber-function that converts every HTML file downloaded in temp/html
    to a markdown equivalent, saved to temp/markdown.
    """
    in_path = TEMP_DIR / "html"
    out_path = TEMP_DIR / "markdown"

    files = list(in_path.iterdir())
    total = len(files)

    for index, path in enumerate(files, start=1):
        print(f"Converting file {index}/{total}")

        html_file_path = in_path / path
        
        markdown = html_to_markdown(html_file_path)

        with open(out_path / path.replace(".html", ".md"), "w") as md_file:
            md_file.write(markdown)
