from mcp.server.fastmcp import FastMCP, Context
from mcp.types import SamplingMessage, TextContent
from mcp.server.fastmcp.prompts import base
from pydantic import Field

mcp = FastMCP("DocumentMCP", log_level="ERROR")


docs = {
    "deposition.md": "This deposition covers the testimony of Angela Smith, P.E.",
    "report.pdf": "The report details the state of a 20m condenser tower.",
    "financials.docx": "These financials outline the project's budget and expenditures.",
    "outlook.pdf": "This document presents the projected future performance of the system.",
    "plan.md": "The plan outlines the steps for the project's implementation.",
    "spec.txt": "These specifications define the technical requirements for the equipment.",
}


@mcp.tool(
    name="read_doc_contents",
    description="Read the contents of a document and return it as a string"
)
def read_document(
    doc_id: str = Field(description="Id of the document to read")
):
    if doc_id not in docs:
        raise ValueError(f"Doc with {doc_id} not found")

    return docs[doc_id]

@mcp.tool(
    name="edit_document",
    description="Edit a document by replacing a string in the documents content with a new string.")
def edit_document(
    doc_id: str = Field(description="Id of the document to be edited"),
    old_str: str = Field(description="The text to replace. Must match exactly including the white space"),
    new_str: str = Field(description="The new text to insert in place of the old text.")
):
    if doc_id not in docs:
        raise ValueError(f"Doc with id {doc_id} not found.")

    docs[doc_id] = docs[doc_id].replace(old_str, new_str)


@mcp.tool(
    name="summarize",
    description="It's used to summarize a provided text."
)
async def summarize(
    text_to_summarize: str = Field(description="The text that needs to be summarized"),
    ctx: Context = None,
):
    if ctx is None:
        raise ValueError("Context not provided")

    await ctx.info("Preparing the prompt")
    await ctx.report_progress(1, 100)

    prompt = f"""
    Please summarize the following text:
    {text_to_summarize}
"""

    await ctx.info("Preparing the sampling message.")
    await ctx.report_progress(5, 100)
    result = await ctx.session.create_message(
        messages=[
            SamplingMessage(
                role="user",
                content=TextContent(type="text", text=prompt)
            )
        ],
        max_tokens=4000,
        system_prompt="You are a helpful research assistant."
    )
    await ctx.info("Received the sampling message response")
    await ctx.report_progress(98, 100)

    if result.content.type == "text":
        await ctx.info("Processed the sampling message")
        await ctx.report_progress(99, 100)
        return result.content.text
    else:
        raise ValueError("Sampling failed")

@mcp.resource(
    "docs://documents",
    mime_type="application/json"
)
def list_docs() -> list[str]:
    # return [key for key in docs]
    return list(docs.keys())


@mcp.resource(
    "docs://documents/{doc_id}",
    mime_type="text/plain"
)
def fetch_doc(doc_id: str) -> str:
    if doc_id not in docs:
        raise ValueError(f"Doc with id {doc_id} not found")

    return docs[doc_id]


@mcp.prompt(
    name="format",
    description="A command that allows the user to convert any text to the Markdown format"
)
def format_document(
    doc_id: str = Field(description="Id of the document format")
) -> list[base.Message]:
    prompt = f"""
Your goal is to reformat a document to be written with markdown syntax.

The id of the document you need to reformat is:
<document_id>
{doc_id}
</document_id>

Add in headers, bullet points, tables, etc as necessary. Feel free to add in structure.
Use the 'edit_document' tool to edit the document. After the document has been edited, respond with the final version of the doc. Don't explain your changes.
"""

    return [base.UserMessage(prompt)]


@mcp.prompt(
    name="summarize",
    description="A command that allows to summarize the content of a document."
)
def summarize_document(
    doc_id: str = Field(description="The id of the document to be summarized")
) -> list[base.Message]:
    prompt = f"""
Use this prompt:

Your goal is to write a concise summary of a document.

The id of the document you need to summarize is:
<document_id>
{doc_id}
</document_id>

Read the whole document first. Capture what the document is about, its key points, important facts, and any conclusions or action items. Remove repeated or low-value content. Keep the meaning exact. Use short paragraphs or bullets when that improves clarity. Do not add information that is not in the document. If a key point is unclear or missing, say so.

Use the document reading tool to read the document. Then respond with the final summary only. Do not explain your process.
"""

    return [base.UserMessage(prompt)]


if __name__ == "__main__":
    mcp.run(transport="stdio")
