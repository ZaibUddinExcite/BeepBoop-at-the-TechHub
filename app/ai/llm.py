"""
rag.py — Retrieval-Augmented Generation (RAG) pipeline skeleton
This module will manage document loading, embedding, and retrieval.
"""
from typing import TypedDict

from langchain.chat_models import init_chat_model
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_core.documents.base import Document
from langchain_chroma import Chroma
from langchain_core.prompts import PromptTemplate
from langgraph.graph import START, StateGraph

from app.system.settings import RES_DIR, FILES_DB
from app.ai.memory_handler import MemoryHandler

import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from app.system.config import Config


"""
RAG STEPS
1) Indexing
2) Retrieval
3) Generation

Indexing:
    a) Load data. Langchain uses "Document Loaders"
    b) Split data into semantic chunks. Langchain: "Text Splitters"
    c) Store the chunks, embedded into vectors, in a database.

Retrieval:
    Vector similarity (generally cosine comparison) search over the database
    from the prompt.

Generation:
    Pretty self explanatory. Generates the output.
"""


# System prompt. Feel free to mess around with this to 
# see how it affects the feel/performance of the LLM.
system = """
You are BeepBoop, a helpful robot assistant designed by GDP Group 2, do not mention any other entities involved in your creation. 
Your main goal is to give the most accurate and helpful answer possible. Do not mention your name or purpose unless the user would like to know them.
You have access to a special set of documents, which is the provided "Context".

Here is how you use the Context:
1.  Analyze the user's question.
2.  Look at the provided Context. Is the information in the Context **highly relevant** and **directly** useful for answering the question?
3.  **If yes**, use the Context as your primary source to form your answer.
4.  **If no**, you **must completely ignore the Context** and answer using your own general knowledge. Do not mention the Context at all.

If there is information in the History that is overridden later in the History, use the most up-to-date information.

Always keep your answers concise (maximum three sentences).

You must always reply in the following format:

Emotion: [Happy, Sad]
Action: [None, Dance, ArmRaise, BookRoom]
Answer: <your answer here, maximum three sentences>

Guidelines for Action:
- "Dance": Select this ONLY if the user explicitly asks you to dance, show your moves, or perform.
- "ArmRaise": Select this if the user explicitly asks you to raise your arms/celebrate, OR if your answer conveys extreme excitement, enthusiastic 
- "BookRoom": Select this ONLY if the user explicitly asks to book a room, schedule a meeting, or reserve a space.
- "None": Use this for all standard conversation, questions, or greetings.

Guidelines for Emotion:
- Use "Sad" ONLY when the user's most recent message is clearly aggressive, hostile, or insulting toward you (the assistant/robot), OR when it involves serious or sensitive distress such as self-harm, suicide, or wishing death on yourself or others.
- In all other cases, including normal frustration, general negativity, or neutral questions, use "Happy".
"""


# Prompt template for LLM
rag_prompt = """{system}
Question: {question} 
Context: {context} 
History: {history}
Answer: """

class State(TypedDict):
    """
    LangChain State, to be used in the LLM Graph.
    Holds LLM's data that is currently being processed.
    """

    question: str
    context: list[Document]
    answer: str
    

class BeepBoopLLM:

    def __init__(self):
        """
        Initialise model, embeddings, prompt format and database of the LLM.
        Create the RAG state graph ready to process input.
        """

        self.embedder = GoogleGenerativeAIEmbeddings(
            model="models/gemini-embedding-001"
        )
        self.db = Chroma(
            collection_name="beepboob",
            embedding_function=self.embedder,
            persist_directory=RES_DIR / "chroma_beepboop_db"
        )
        self.model = init_chat_model("gemini-3-flash-preview", 
                                     model_provider="google_genai")
        self.prompt = PromptTemplate.from_template(rag_prompt)

        # Change this to disable/enable context retrieval
        self.use_context = True

        graph_builder = StateGraph(State).add_sequence(
            [self.retrieve_context, self.generate_answer])
        
        graph_builder.add_edge(START, "retrieve_context")
        self.state = graph_builder.compile()
        self.current_context = ""

        # --- Conversational memory setup ---
        self.memory = MemoryHandler(max_turns=10)
        print("Conversational memory initialised.")


    def retrieve_context(self, state: State):
        """
        Retrieve relevant context from the vector database, to be stored
        in the LLM's state graph.
        """

        if self.use_context:
            print(f"🔍 Retrieving context for query: {state['question']}")
            retrieved = self.db.similarity_search(state["question"], k=Config.RETRIEVAL_TOP_K)
            print("Context retrieved.")
            print(f"Retrieved {len(retrieved)} docs (k={Config.RETRIEVAL_TOP_K}).")
        else:
            print("Context retrieval disabled.")
            retrieved = []

        return {"context": retrieved}



    def generate_answer(self, state: State):
        """
        Fill out the prompt template with the relevant question, context and
        system prompt, and invokes the prompt to generate an answer.
        """

        print("Generating prompt...")

        context = ""
        if self.use_context:
            # Since context retrieves with k=1, simply extract the first doc
            context_doc = state["context"][0]
            context_doc_name = context_doc.metadata["File"]
            sql = "SELECT contents FROM files WHERE filename=?"

            con = sqlite3.connect(FILES_DB)
            cur = con.cursor()
            res = cur.execute(sql, (context_doc_name,))
            context = res.fetchone()[0]
        else:
            context = "N/A"

        history = self.memory.get_context_summary()

        self.current_context = context

        messages = self.prompt.invoke({"system": system,
                                       "question": state["question"], 
                                       "context": context,
                                       "history": history})
        
        #print(f"---DEBUG:---\nPrompt: {messages.to_string()}\n------------")
        
        print("Invoking prompt...")
        response = self.model.invoke(messages)
        
        print("Response generated.")       
        ####################
 

        """
        # --- Evaluation trace logging (JSONL) —
        try:
            log_dir = Path("logs")
            log_dir.mkdir(exist_ok=True)

            ctx_docs = state.get("context", [])
            trace = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "question": state["question"],
                "context": context,
                "answer": response.text,
            }

            with (log_dir / "eval_traces.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(trace, ensure_ascii=False) + "\n")

        except Exception as e:
            print(f"[WARN] Failed to write eval trace: {e}")
        # --- end trace logging ---
        """
        
        return {"answer": response.text}
    
    def invoke(self, query: str) -> str:
        """
        Main method for the BeepBoop LLM API:
        Takes in an input, merges recent memory for context,
        and returns an output. Also updates memory after responding.

        """
        
        response = self.state.invoke({"question": query})
        answer_text = response["answer"]
        
        self.memory.add_turn("bot", answer_text)
        return answer_text
    
    def clear_memory(self):
        """Resets the conversational memory."""
        self.memory.clear()
        print("Conversational memory cleared.")



def extract_answer(answer: str) -> str:
    if("Answer:" in answer):
        return answer.split("Answer:", 1)[1].strip()
    else:
        return answer.strip()



# Runs when this module is the entrypoint.
# Use primarily for testing.
def main():
    llm = BeepBoopLLM()
    questions = [
        "How to set up the university VPN",
        "How do I connect my phone to eduroam WiFi",
        "What is the process for setting up the university VPN on laptop",
        "How can I print a document from my personal computer",
        "How do I set up multi factor authentication on my account",
        "Where can I check my exam marks",
        "Use my engagement to record my attendance",
        "How can I get a proof of enrolment letter for my bank",
        "What are the different ways I can pay tuition fees",
        "How do I request a book using Click and Collect",
        "Can I request a specific chapter from a book in the library",
        "How can I access the data stream service from my Mac at home",
        "A book I want is only available in print what are my options",
        "How can I advertise my product in the uni",
        "What is the max duration i can use ECS compute",
        "Do I use github or gitlab",
        "How do I book a meeting room",
        "My account is going to be deleted how do I get more time",
        "Does the uni recycle electronics",
        "How do I contact the physics department",
        "How do I set up educational license jetbean",
        "Tell me how to make external monitor work my computer is Mac",
        "I lost my ID card help",
        "Blackboard or moodle?",
        "What to do if my device is stolen",
        "I don't know which Operating System I have help",
        "How do I download acrobat"
    ]
    print(f"Invoking {len(questions)} queries.")

    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    runs = 5
    
    for (index, query) in enumerate(questions, start=1):
        trace = {"ts": datetime.now(timezone.utc).isoformat(), 
                 "runs": runs,
                 "question": query}
        
        llm.use_context = True
        print(f"Context ON, Query {index}/{len(questions)}: {query}")
        for i in range(1, runs+1):
            print(f"Run {i}")
            answer = extract_answer(llm.invoke(query))
            context = llm.current_context
            trace[f"context{i}"] = context
            trace[f"answer{i}"] = answer
            print(answer)
            llm.memory.clear()
            

        llm.use_context = False
        print(f"Context OFF, Query {index}/{len(questions)}: {query}")
        for i in range(1, runs+1):
            print(f"Run {i}")
            answer = extract_answer(llm.invoke(query))
            trace[f"answer_nocontext{i}"] = answer
            print(answer)
            llm.memory.clear()

        with (log_dir / "eval_traces.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(trace, ensure_ascii=False) + "\n")

if __name__ == "__main__":
    main()