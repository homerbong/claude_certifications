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

## Sampling (Deprecated)

It's a technique used by MCP servers to ask the MCP client to make a request to an LLM on their behalf. It shifts the responsibility and cost of text generation from the server to the client. The basic flow is:
1. Server creates a prompt asking for text generation
2. Server sends a sampling request to the client
3. Client calls LLM with the provided prompt
4. Client returns the generated text to the Server
5. Server makes use of the generated and returns its final response.

### Benefits
- Reduces server complexity
- Shifts cost burden to the client
- No API keys needed on the server side.
- Perfect for public servers.

### After Deprecation
Integrate directly with the LLM provider APIs instead of sampling.

### When to use?
It's most useful on publicly available MCP servers to avoid users to generate text at your expense but you still want to provide a capability that incorporates LLMs.

## Logging and Notifications (Deprecated)
It is the capability of the MCP server to notify the client of progress and information about the progress being made in real time during the tool execution. This is only a communication method. The presentation is up to the client implementation.

### After Depracation
Write directly to `stderr` (stdio) or use OpenTelemetry instead of Logging.

## Roots (Deprecated)
It's a way to give an MCP server access to certain files or folders on your local machine. They tell the server which files can be accessed on the machine. MCP SDK doesn't automatically enforce root restrictions. it needs to be implemented by the server developer. The server should check them on a regular basis.

### Benefits
- **User-friendly**, avoids the burden of providing full paths
- **Focused Search**, The agent looks only in approved directories
- **Security**, prevents accidental access to sensitive files outside approved areas
- **Flexibility**, they can be provided through tools or inject them into prompts

### After Depreaction
Pass directories or files via tool parameters, resource URIs, or server configuration.

## JSON message types
**WARNING**: After the [2026-07-28 revision](https://modelcontextprotocol.io/specification/2026-07-28/changelog) servers no longer start requests of their own.
Communication in MCP is handled using JSON messages. An example of the messages are:
```json
{
    "method": "tools/call",
    "params": {
        "name": "add",
        "arguments": {
            "a": 5,
            "b": 3
        }
    }
}
```
This is based on the Typescript definition:
```ts
export CallToolRequest extends Request {
    method: "tools/call";
    params: {
        name: string;
        arguments: { [key: string]: unknown };
    };
}
```
There are two main categories of messages:
- Request - Result messages used for bidirectional communication: the messages are generally identified by a prefix determining the function of the message and a `Request` or `Result` suffix which says if it's the initiating party message or the receiver who sent it.
 - `CallToolRequest` <-> `CallToolResult`
 - `ListPromptsRequest` <-> `ListPromptsResult`
 - `ReadResourceRequest` <-> `ReadResourceResult`
 - `InitializeRequest` <-> `InitializeResult`
- Notification messages used for unidirecitional communication:
 - `ProgressNotification`
 - `LoggingMessageNotification`
 - `ToolListChangedNotification`
 - `ResourceUpdatedNotification`
Requests can be sent by the Client to the Server and only before the revision the Server could also send requests to the Client and receive a response.

## The STDIO transport
**WARNING** After the [2026-07-28 revision](https://modelcontextprotocol.io/specification/2026-07-28/changelog) the spec drops the initialize handshake.
It is a communication channel between the Client and the server. It is being used when the Client initializes the server as a subprocess and therefore the two processes can communicate through the `stdin` and `stdout` channels. Client sends a message to the Server using the latter's process `stdin`. The Client reads messages from the Server from its `stdout`.

## The streamableHTTP transport
**WARNING** With the [2026-07-28 revision](https://modelcontextprotocol.io/specification/2026-07-28/changelog) there is no initialization and no session ID as MCP becomes stateless. Every request carries its protocol version and client capabilities in `_meta`. Both clients and servers should identify themselves on each request and response.
It is a communication channel that allows an MCP client to reach a server hosted on a separate remote machine. It opens the possibility of public MCP servers that anyone can access. The problem with HTTP is that while it is easy for the client to send a request to the server, the opposite is not really possible. Consider that the server might not know the client's address or the latter might not be publicly available.

There is a workaround to make HTTP transport to allow for bidirectional messaging but if you want to stay within the HTTP constraints you need to set these configurations:
- `stateless_http` to `true`
- `json_response` to `true`

### Workaround (Deprecated)
In order to avoid the limitations of the HTTP transport, when the initialization handshake is done the Server `InitializeResult` sends in the response headers the `mcp-session-id` which is then acknowledged in a request header on the `InitializedNotification`. At this point the client can make an optional `GET` request to the server's `/mcp` endpoint with the same request header which starts an Server Sent Event (SSE) connection which can be kept open for an arbitrary amount of time. This is what allows the server to send requests to the client. 
When a `CallToolRequest` is sent to the `POST` `/mcp` endpoint another SSE connection with the same session id is created which is going to be dropped as soon as the `CallToolResult` is sent.
`ProgressNotification` is sent on the SSE channel opened with the `GET` request. `LoggingMessageNotification` and `CallToolResult` is sent through the `POST` request SSE channel.

### `stateless_http` set to `true`
This is used when the MCP server is expected to scale horizontally. This generally implies putting a load balancer in front of the multiple server instances. But not all requests made to the load balancer will be initialized with the same server instance which would imply that there must be a lot of coordination between the instances of the server.
To avoid this complication, setting `stateless_http` to `true` remove the session id from the header so it won't be possible to initialize the SSE connections. Additionally this implies that the `InitializeRequest` is not necessary anymore which reduces the amount of requests made to the server.
This disables sampling (since it's a request from the server to the client) and progress notifications.

### `json_response` set to `true`
This means that the `POST` requests can't be streamed anymore. Once again this means that there is no SSE connection established. This means that the `ToolCallRequest `will wait until the tool execution finishes and returns a `ToolCallResult`. This disables logging.
