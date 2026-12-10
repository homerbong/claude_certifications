# MCP

## Introduction

### What?
A communication layer that provides an agent with context and tools out of the box.

### What problem it solves?
It moves the burden of creating and maintaining tools for a set of services, especially when they provide a huge set of functionalities (see github for example)

### How it works?
It wraps many functionalities and it exposes as a standardized set of tools.

### Who authors them
Anyone but in the many cases it's service providers that want to expose their product functionalities.

### Why not an API?
Because agents can't call them directly. They need to be wrapped by tools.

## MCP Client

### What?
The communication bridge between your server and MCP servers.

### Transport Agnostic
It means that it can communicate over different protocols depending on your setup:
- Standard IO
- HTTP
- WebSockets
- Various network protocols.

### MCP Communication
They exchange messages. They are defined in the MCP [spec](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/index#messages). Some examples:
- `ListToolsRequest` to which the server responds with a `ListToolsResult`
- `CallToolRequest` (execute the code for a given tool with given params) to which the server responds with a `CallToolResult` 

### Example whole flow
![Whole flow example](assets/mcp_flow.png)

## What does it provide
An MCP provides access to these functionalities:
- Tools, **Model controlled**: the agent decides when to use them and they provide additional fucntionalities to it, such as editing a cloud stored document
- Resources, **App-controlled**: the app (such as a CLI or an UI) decides when to call these and how to use the data that is being fetched, e.g. listing the available documents in our cli.
- Prompts, **User-controlled** since the user decides when to use them and they are generally used for complex workflows that can be triggered by a command in the cli, a button click or menu option.

### Tools
Tools are functions or apis that the agent can call. They are identified by a name and a description that explains what functionalities they expose, when to call them and when not. They can define an input schema which are basically the parameters passed to the function and the output schema used for the response. Tools are being exposed to the llm as one separate parameter in the requests.

### Resources
Resources is data that is exposed to the agent and that can be easily mentioned through the `@` symbol and this retrieves the data and includes in the prompt to the llm. Resources are exposed to the user using the agent and they are read operations from the MCP server. They are similar to GET request handlers in a typical HTTP server and can return any type of data (strings, JSON, bynary, etc.) Generally a resource will be structured as: 
- the actual content of the data
- a mime type to give the client a type
- other metadata about the resource
Resources can be:
- direct: it has an URI that is always the same, e.g. `docs://documents`
- templated: it has an URI that allows for parameters, e.g. `docs://documents/{doc_id}`

### Prompts
They are predefined instructions to be passed to the llm. They are exposed to the users as commands triggered by the `/` symbol. A prompt defines a set of User and Assistant messages that can be used by the client. These should be high quality, well-tested, and relevant to the overall purpose of the MCP.
Clients can request the prompt an any time and they can provide arguments to them which means tha the prompt can be reusable, parametrized, and customizable through variables. They are particularly useful for complex workflows where you want to ensure he LLM receives properly structured instructions every time.
