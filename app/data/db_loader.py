from langchain_community.document_loaders.telegram import text_to_docs
from langchain_core.documents.base import Document
from langchain_chroma import Chroma
from langchain_text_splitters import RecursiveCharacterTextSplitter, MarkdownHeaderTextSplitter
import time
from dotenv import load_dotenv
from app.system.settings import TEMP_DIR
import sqlite3
from pathlib import Path

from app.system.settings import FILES_DB

load_dotenv()




# Initialise the text splitter for document chunking.
text_splitter = RecursiveCharacterTextSplitter(chunk_size=600,
                                               chunk_overlap=120)

# The headers that our MDSplitter should split on.
headers_to_split_on = [
    ("#", "Title"),
    ("##", "Section")
]

md_splitter = MarkdownHeaderTextSplitter(headers_to_split_on)


# Mayble split into a chunking func and a SQL DB func? If have time
def chunk_markdown(dirs: list[Path]) -> list[Document]:
    """
    Takes a list of directories markdown files are stored in, and
    performs chunking on them. 
    
    Returns a list of LangChain Documents.
    """

    docs = []

    
    database_path = FILES_DB

    # Delete database if it already exists
    if database_path.exists():
        print(f"Found database {database_path.name}, deleting...")
        database_path.unlink()

    # Establishes a connection with the SQLite file db
    con = sqlite3.connect(database_path)
    cur = con.cursor()
    print(f"Connected to SQLite database: {str(database_path)}")

    # Init SQL Table
    cur.execute("CREATE TABLE files(filename, contents)")

    print("Created database table files")

    print("Loading documents...")

    # Get list of all markdown filenames
    uris: list[Path]
    uris = []
    for dir in dirs:
        print(f"Adding files from {dir.absolute()}")
        uris.extend(dir.iterdir())
    
    uri_length = len(uris)

    for index, uri in enumerate(uris, start=1):
        print(f"Splitting URI {index}/{uri_length}")

        filename = uri.name

        with uri.open("r") as text_file:
            # SRead the text from the markdown file
            text = text_file.read()

            # Split the document first by headers, then by characters
            splits_md = md_splitter.split_text(text)
            splits_char = text_splitter.split_documents(splits_md)

            # Update metadata for splits, containing filename and sequence num.
            for (index, split_char) in enumerate(splits_char):
                split_char.metadata = {"File": filename, "Sequence": index}

            # Load document text with filename: contents into SQLite database
            sql = "INSERT INTO files VALUES (?, ?)"
            cur.execute(sql, (filename, text))

            # Add splits to the list of documents to embed into the ChromaDB
            docs.extend(splits_char)

    print("Documents loaded.")
    
    # Finalise SQL table.
    con.commit()
    print("SQL table commited.")

    return docs
    
    
def embed_docs_to_db(db: Chroma, docs: list[Document], stagger=1000):
    # Embedding (staggered, to avoid ratelimits for Gemini)
    total = len(docs)
    current = 0
    print(f"Embedding {total} documents to the Chroma DB.\nCurrent embedding chunk "
          f"size: {stagger}.")
    while current <= total:
        staggered_splits = docs[current:current+stagger]
        _ = db.add_documents(documents=staggered_splits)
        current += stagger
        
        if current<total:
            print(f"{current}/{total} documents embedded. Waiting for 90 seconds.")
            time.sleep(90)    
        else:
            print("All documents embedded into Chroma DB.")
