from seleniumwire import webdriver
from selenium.webdriver.chrome.options import Options
from bs4 import BeautifulSoup
from app.system.settings import RES_DIR, TEMP_DIR
import json
import time

# /usr/bin/google-chrome-stable --remote-debugging-port=9222 --user-data-dir=/tmp/chrome

# Running chrome session with those switches must be active.

options = Options()
options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")

dr = webdriver.Chrome(options=options)

def gather_links():
    """
    Gathers the links from the knowledgebase and saves them to kb_links.json. 
    Must be available to your account open on browser, and must have scrolled 
    all the way down the list to load every page.

    """
    source = dr.page_source
    soup = BeautifulSoup(source, "html.parser")
    kb_box = soup.find("div", {"class": "panel-body kr-no-padding"})
    kbs = kb_box.find_all("div", {"class": "kb-article-summary"})
    links = [kb.find("h3").find("a")["href"] for kb in kbs]

    file_path = RES_DIR / "kb_links.json"
    with open(file_path, "w") as jsonfile:
        json.dump(links, jsonfile)

    print(f"{len(links)} links gathered and dumped to {file_path}")

def load_html_from_links():
    """
    Opens the links form kb_links.json and saves the HTML files in the
    temp directory temp/html.

    Must be logged in to student KB on open, connected browser to work.
    """

    links = []
    link_base = ""

    delay = 3 # milli delay between page loads

    file_path = RES_DIR / "kb_links.json"
    html_path = TEMP_DIR / "html"
    with open(file_path, "r") as jsonfile:
        links = json.load(jsonfile)

    total = len(links)
    count = 0
    for link in links:
        count +=  1
        link_full = link_base + link
        dr.get(link_full)
        time.sleep(delay)

        HTML = dr.page_source
        title = dr.title

        if "/" in title:
            title = title.replace("/", "-")
            
        with open(html_path / (title + ".html"), "w") as html_file:
            html_file.write(HTML)
            print(f"Saved HTML file {title}.html [{count}/{total}]")




if __name__ == "__main__":
    dir_path = RES_DIR / "kb_links.json"
    with open(dir_path, "r") as jsonfile:
        links = json.load(jsonfile)
        print(len(links))
    
    load_html_from_links()
