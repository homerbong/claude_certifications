# MSO Foundations

## Tokens

They are the unit of input, output and cost. Characters-per-token depend on the tokenizer, they might not be accurate and they might need to confirmed at build time. Everything is counted in tokens:
- prompt
- conversation history
- tool definitions and results
- response of the model
They are used for pricing, the unit the api bills in, and for budget to estimate the cost of a feature.

## Context window

The maximum number of tokens per model request. It holds everything:
- system prompt
- full conversation
- tool definitions and results
- injected documents
- model result
A request larger than the context window is rejected with a validation error. A request that fits the context window might still reach the limit during generation and this will return a partial result with the `model_context_window_exceeded` stop reason.
Long sessions require to summarize history before new calls.

## Sampling

The same prompt will produce different results due to sampling: next tokens are selected from a probability distribution. This can be controlled by temperature: low temperature concentrates probability on the most likely tokens while higher spreads it out.
The newest Claude models do not accept non-default sampling parameters so setting `top_p`, `top_k` or `temperature` params returns a 400 error. In such a case behavior is steered through prompting instead. `temperature` set to 0 does not guarantee identical outputs.

## Non-determinism

It's the primary consequence of sampling. You should not assert the exact text of a response. Asset on a property that must hold: structure, required fields and value ranges. Use eval with a model-graded judge for asserting meaning.

## Models

- Fable -> coding, agentic work and complex reasoning
- Opus -> demanding work, planning
- Sonnet -> balanced default
- Haiku -> speed and cost efficiency for relatively simple tasks
Start with Sonnet. Move to a higher model when an eval shows a drop in quality. Move to Haiku when a lower quality bar is acceptable.

## Reasoning modes

It is used to set how much a model should be thinking before giving a result. The current models use adaptive thinking which means that the model decides how much to think (rather than using `budget_tokens` param) and the depth can be tuned with a `effort` param. Reasoning is excluded from responses. A summary for display can be requested. It implies cost so it should be used on hard, multi-step problems. Avoid it on lookups or classification. It is configured per request and the configuration must be checked at build time.

## Prompting modes

- Zero-shot: only instructions
- One-shot: instructions plus an example
- Multi-shot: instructions plus multiple examples
Examples are not training data. They are part of the prompt and give instructions to the model on the expected output.
The ideal choice is a compromise since examples will haave a cost. For simple tasks with obvious output use zero-shot. Use examples when the output:
- has a specific structure or casing
- missing a specific edge case
Combine prompting modes with models as more capable models models might have more success with zero-shot while smaller models might need more examples. All depends on budget.

## API: REST and SDK

The Claude API is normally accessed through a REST API which has convenient SDKs for Python, TypeScript and other languages which spare the burden of handling auth and building requests for example.
There are different ways of using the APIs

### Synchronous
Traditional requests which wait for a complete response before returning it. Use it for short responses or backend jobs that can wait for a long time.

### Streaming
Uses SSE to return incrementing pieces of the response. Use it for immediate feedback but it has the disadvantage of having to reassemble the pieces into the final message.

### Asynchronous patterns for high volume work
Python SDK exposes an async client. In TypeScript the standard client uses Promise-based methods.
The Message Batches API is a separate pattern for bulk offline workloads. You submit a set of requests for which you receive an id and you can poll for the completion status. They can take up to 24 hours to complete but run at a lower per-token cost due to latency. Useful for offline pipelines, eval runs, bulk jobs that no one waits for or where cost matters more than the waiting time.

# Production-grade prompting, agents & tool-use

If a prompt works locally it does not mean it will survive production use. There are several techniques to read a failed output and understand where to apply the fix which is not simply adding more words to the prompt.

- Output constraint
 - Observed behaviour: result comes in the wrong shape; a sentence when you expected a word, prose when you expected j son
 - Why: without a constraint on the shape the model will return plausible text which varies due to sampling;
 - Examples: "use one of the following labels: LOW, MEDIUM, HIGH", "return a json object with the following schema: { ... }"
- System prompt
 - Observed behaviour: the content is off and the model answers a wider question than you asked and it gets worse deeper into the conversation
 - Why: the system prompt is applied to all responses; setting the role, scope, rules in format will ensure more consistent results; it's a behavioural contract and persistent instruction layer for the whole session;
 - Examples: "You are a software architect. You need to provide a document explaining the content of the PR. Use STE100 in your answer."
- Multi-shot
 - Observed behaviour: although the content is right the structure is off not the way you wanted it to be.
 - Why: providing examples steers the shape of the response towards the desired structure which can be hard to communicate with an instruction; they show rather than just tell; you can use examples from your highest-scoring evaluation outputs rather than writing them from scratch;
 - Examples: "<sample_input>Apple, pears, bananas</sample_input><ideal_output>Fruits</ideal_output>"
- Variant constraint
 - Observed behaviour: the prompt works on most cases but fails on specific variants and edge cases
 - Why: since the prompts was validated against a narrow set on inputs adding the failing variant in the constraint or adding it as an example helps the model to provide the expected behaviour
  - Examples: "Return the category the list of objects belong two. When not all objects belong univocally to the same category say it's mixed and return a category that most objects can belong to."
- XML tags
 - Observed behaviour: the result confuses inputs with instructions
 - Why: helps the model understand the boundaries between the different sections of the prompt; it can be used to identify examples, code sections, documentation and references rather than letting the model deducing which one is which;
 - Examples: "<my_code>", "<docs>", "<examples>"

## Wrong output shape of a classification prompt

You have a classification prompt, e.g. one to classify support tickets into three categories, but even though it functionally works it does not return a reliable response in terms of the shape as it changes the labels, either in name or casing, it sometimes returns a sentence, others a list and so one.
The main problem is that the prompt is missing a structured output constraint.
Starting from the prompt below we'll add constraints.
```
System: "You are a support classifier. Classify the ticket."


User: <ticket>I was charged twice for the same month.</ticket>
```
Improvements to make on first iteration:
- Add specific list of labels to apply to the tickets (Variant).
- Add indications on how the output should be shaped (Output constraint).
- Examples of an input-output desired result. (Few-shot)
The prompt, which already had a system prompt then becomes:
```
System: "You are a support classifier. Classify each ticket into exactly one of: BILLING, TECHNICAL, ESCALATION. Return only the label. No other text"

<sample_input>My account shows two charges for April</sample_input>
<ideal_output>Billing</ideal_output>

<sample_input>The API keeps returning a 429 error.</sample_input>
<ideal_output>TECHNICAL</ideal_output>

User: <ticket>I was charged twice for the same month</ticket>
```
In this case we ended up using all techniques but it's not really necessary to do it. We should generally tend to keep the prompt as simple as possible as it makes it easier to debug and not all tasks need additional complexity. For example a prompt to summarize text might not need an schema or examples. Remember to diagnose before adding more so if adding more instructions still leads to a failing result then you might have misdiagnosed the cause.

## API structured outputs

The api allows to apply constraints not only in the prompt as we've seen in the previous examples. It is called **structured outputs** and it forces the model to produce output against a provided JSON schema. This can cover the following situations:
- specifying the `output_config.format` parameter with type `json_schema` will make the model return content following the schema everytime so you can parse the text and transform into an object that you can use in your code. This allows extracting fields from a support ticket or formatting an api response avoiding the parse-and-retry code.
- strict tool use constrains the model to validate the input it would send to a tool call against the input schema you provided; use it when you notice that the model is providing malformed arguments to you tool calls.
Schema constraints are useful for production because they provide reliability but on the other side this generates additional costs so it might not be worth it to be applied on every task. These costs are:
- The first request on a new schema is slower because it is being compiled into a grammar before it can constrain the output. This implies latency but this can be partially avoided since compiled grammars are cached for 24 hs. It makes sense to use it on frequently used schemas.
- More input token rises as the api injects it into the system prompt. This must be considered when volumes rise.
- The schema is not returned in case of possible failures: when the model refuses a request for safety reason (`stop_reason` is `refusal`) or when the request reaches the `max_tokens` limit (`stop_reason` is `max_tokens`)
- It does not combine with message prefilling due to incompatibility since you can't expect a message to start with a pattern and return JSON at the same time. Pick the one that fits better.

## Extended thinking: turning reasoning on, calibrating effort, and reading it back correctly

Reasoning is the internal process of the model. It's a block you can find in the API response before the final result block although in the most recent models is omitted by default and you must explicitly request a summary if you want to see it.
In the latest model it's adaptive, which means the model decides how much reasoning each request requires but you can tune depth with the `effort` setting. `budget_tokens` is deprecated and will return a 400 error.
Thinking tokens cost the same as output tokens so you should be using it carefully especially on simple tasks.

### When to use thinking
Using it makes the plan work through dependecies, define better tool selection
- Math derivation
- Multi-hop logic problem
- Planning a sequence of dependent actions
- Agentic loops with plan phase but only on the planning phase not for all calls
Remember that it's useful for hard reasoning and planning tasks where a wrong answer might would end up being more expensive but using it also implies additional blocks in the conversation so that will also cause additional costs.

### When not to use
Increases cost without additional benefits. Prompts with output constraints are a better choice.
- Mechanical tasks
- Lookup tasks
- Classification
- Format conversion
- Extracting a field
- Short factual answers

### The carry-back rule: thinking blocks must return to the API unchanged.
When reasoning is enabled, you will need to return all blocks, untampered and unmodified in the next request. Each block has a signature and it's encrypted so editing, summarizing or dropping it to save context will make the request fail. There are other techniques to solve for that.

## Tool schemas Claude selects correctly: definition, loop, and calling patterns

Tools are capabilities that your application is giving to the model. They are implemented inside your application and only definitions and schemas are given to the model which then decides whether to call them or not and which parameter to provide to them. It's your application's responsibility to handle the return correctly and to not break the model's loop.
The tool use flow:
1. Define schema: name, description and input schema. The model uses this to determine whether to use it or not
2. Make an API request
3. The request will return with a `tool-use` block containing the tool name, a unique id and the input arguments. It will contain the `stop_reason: tool_use`.
4. You application will now need to run the code associated with the tool. The conversation has already an assistant turn and since the model is stateless it won't keep an open connection.
5. Once you code finishes executing it will now need to make a new API request containing the conversation history, including the tool call block and a new block with the tool result from the execution of your code.
6. The model continues its work taking into the account the result of the tool call as part of its context.

### Message block structure in a tool-use conversation
A request to the API can contain any of these blocks. In order to preserve the context of the session they must not be modified or tampered with and they must maintain the original order.
#### `text` block
- Role: assistant
- Contains model prose
- It can appear at any time and be returned and can even be sent before a tool use block in the same response. It must 
#### `tool_use` block
- Role: assistant
- Contains: tool name, a unique id and the input arguments
- It must be followed by `tool_result` block with the same id and the result. The API rejects it otherwise.
#### `tool_result` block
- Role: user
- Contains: matching `tool_use` id, the result content and an option `is_error` flag set to true when there is a problem with the code execution.
- It must be preceded by a `tool_use` block with a matching id. In case of multiple tool calls in the same turn the results can appear in a different order but all the tool calls must have their corresponding tool result in the next API request.
#### `thinking` block
- Role: assistant
- Contains: the model's internal reasoning.
- It must be returned untampered. Verified by a signature. 

### Schema anatomy
1. Name: a short specific identifier such `get_balance`. Avoid generic names such as `get_data`.
2. Description: it must explain the purpose of the tool, when to call it and when not. For "*use this to find information*" is too generic while "*use this to retrieve current balance for an account. do not use it for transaction history*" is a good example.
3. `input_schema`: JSON schema of the parameters to be passed to the tool. You can have required and optional parameters. Overlapping parameters is a common source of wrong tool calls.

### Schema design choices
Schema must not be vague, under-described or missing required fields as this will produce tool calls that look correct but pick the wrong tool, pass malformed inputs or loop unnecessarily.
#### Subtask dependency
The model by default can call mutliple tools per turn in parallel.
If one tool's result depends on another in the sense that the output of the former must be fed as input of the latter then the recommended approach is to send `disable_parallel_tool_use` set to `true` so that the model calls only one tool per turn.
#### Required fields
The values that necessarily need to be passed into your tool execution code must be marked as required. It does not make sense to mark all fields as required to avod the model fabricating values for the fields it does not have information. The way to specify the required fields is through the required array of the input schema.
#### Optional fields
There might fields for which passing no value has meanign. Omit them from the required fields array otherwise the model might invent values just to fill them in when calling the tool
#### Description length
Ideal length should be around 3-4 sentences: what it does, when to use it and when not, what returns and if necessary examples of the valid inputs. Short descriptions might cause the tool to be misused or not used at all. Descriptions that are way too long might hide the trigger conditions.
#### Overlapping parameter types
If two schemas are identical in shape add descriptions to the tools to disambiguate them specifying the domain or the trigger. The model decides using both name and description to decide and then the schema as a secondary signal but if the latter is identical then only name description will be used to decide which tool to use.

### Example
Two tools, one called `search_knowledge_base` and `get_cached_result` have both a description starting with "*use this to find information...*" and this made the model calling the second one before the first one. This happened because the trigger condition looks almost identical. To fix this we need to specify that they are used under different conditions:
```
search_knowledge_base: "Use this to search the knowledge base when the user asks a question that requires looking up current information. Do not use this if the result of a prior search in this session already covers the question."

get_cached_result: "Use this to retrieve a result that was already fetched during this session. Only use this if search_knowledge_base was called earlier in this conversation for the same query."
```
The fixes are:
- The first tool now has an example when not to use it, i.e. exclusion condition.
- The verbiage changes at the beginning so it helps the model to decide better when to use, i.e. the trigger condition.
- Additionally there is a specified dependency between the tools.
Adding tools makes it more difficult for the model to reason on which to choose so good descriptions help the model choose the right one.

### Resume
The models choose the right tool reliably when descriptions are specific and exclusion conditions are stated.
The models might not use the right tool when two tools do similar things and need very long descriptions in order to disambiguate between them. In such a case it's better to merge them into one and add a `type` parameter.

### MCP: third party provied tools
MCP is a communication layer that allow service providers to define the tools and maintain them theirselve relieving the burden of doing the implementations themselves. One example is the GitHub MCP. It's easier to just connect to it instead rather especially as functionalities change and evolve.
In terms of how MCP defined tools in the loop is identical to manually defined tools. They are passed to the model, when they need to be executed a `tool_use` block is issued, the code is executed, and then a `tool_result` needs to be sent.
An important consideration is that if an MCP is connected a list of all tools is initially retrieved (`ListToolsRequest`) and included in the first request. Many MCPs connected imply that many tokens are being used so try registering only the servers that are actively used.
When using the API MCP Connector you control loading cost through an `mcp_toolset` object in the tools array. `mcp_toolset` carries a `default_config` block that applies to every tool on the server and individual tools can be overridden. Two settings matter for context cost:
- `defer_loading` which can be set either inside `default_config` or per individual tool will not load the tool until the model needs it. This reduces cost upfront for a large set of tools.
- `enabled` boolan turns individual tools on or off so you can limit the list of tools to a controlled subset. This requires the `mcp-client-2025-11-20` beta header to be set on the request.
MCP servers can communicate to clients with either STDIO or HTTP (pure or Streamable but the latter is deprecated). Anthropic's MCP connector only supports HTTP-exposed servers so for stdio servers you will need to manage the MCP client connection yourself.

### When to use
#### MCP
When exists and it's well and actively maintained and covers the capabilities you need. Avoid writing unnecessary code. With the API MCP Connector you can't use stdio servers.
#### Manual schemas
There isn't an MCP that covers your specific use case or you need more control over tool scope and description quality. For scope you can still allow or block tools via the MCPTollset configuration. You might still want to define manually the tools for description quality
#### Both 
Use an MCP server for breadth but also limit the number of tools to reduce the model reasoning while choosing a tool. Define manual tools for your own purposes following the good practices for the schema.

## Streaming responses and handling partial output without corrupting state

In non-streamed the result of a request is being returned entirely at the end. This might require quite some time though which might not be ideal for a waiting user. With streamed requests the result will be partially and incrementally returned with events:
- `message_start`: a message is beginning. Set up a content array to collect blocks in
- `content_block_start`: a new content block is opening. It comes with name, id, type and index. Reserve a slot for the new block.
- `content_block_delta`: an incremental piece of a block is sent. Append it to the reserved slot. This implies that a block with JSON content can't be parsed until it's complete.
- `content_block_stop`: the content of the block is complete. Finalize it.
- `message_delta`: it is a change to the entire message. This could include the `stop_reason` and the usage count. Record the information in the message.
- `message_stop`: the stream is complete and the result is finalized. This is now to be considered the same as a non streamed response.
In order not to break requests the golden rule is to not act on partial results. this means that a JSON can't be trustfully parsed until at least a `content_block_stop` event is issued, or don't send a new request until `message_stop` is also issued. Even when the stream stops early for external reasons, such as a timeout or connection issues, you shouldn't use the partial results. It's better to:
- Use a turn only when `message_stop` is issued.
- On an interrupted stream, throw away the partial result and build a new request to avoid failures.
- Check `stop_reason` from `message_delta` as it will help you decide what to do next. A `tool_use` indicates you need to call the code of a tool and then build the tool result block.
- If you're storing the session history in some storage you should append new messages only after the `message_stop` event otherwise the history will be corrupted.
Streaming is useful if your application is user facing to avoid long waiting screens. On the other side it does add complexity to your app as you need to build the messages yourself and handle mid stream interruption. 
It is not recommended for short responses or backend job no one is waiting for. Use the non-streamed for simplicity

## Model selection and keeping multi-turn sessions in budget

The selection of the model has implications on:
- range of cost
- latency
- capabilities
Once the model is set the next step is the context handling for multi-step agent sessions since tool calls, reasoning, and documents can easily fill up the context window. The main questions are: what goes into the context window, what doesn't and what comes back as a summary.

### Model selection
Start with Sonnet. If the evals quality bar allows it drop to Haiku. If it isn't met move to a higher tier until you reach it.

### Context window is not a free resource
Every prompt, tool call, document and message will be filling in the context. If the request is larger than the maximum available context then the request will fail. If it crosses it mid generation then a message will be returned with a partial result and `stop_reason` set to `model_context_window_exceeded`. Old content is not truncated so any of these two situations can be solved by either trimming or summarizing history before the next request goes out. This generally does not happen during development but it's very possible in production

### Strategies for staying in budget
#### Pruning
Go back to a previous message in the history. It's especially useful when the agent has gone down an unproductive path or accumulated debugging back-and-forth which is not necessarily useful for the next task. This will remove all the history past the rewind point so it might loose useful information
#### Compaction
This is `/compact` command in Claude Code and there is a server side API for that as well. It summarizes the whole content of the current history so it mainitains the key information and learning the model acquired. It is useful as the context window is approaching its limit but details might be lost.
#### Clearing
This start a fresh new conversation with empty context. Nothing is maintained from the previous one. Since information is lost this is useful when starting to work on completely different task. If information needs to be passed through separate sessions a memory system might be useful.
#### Subagent Handoffs
Instead of the agent doing some subtasks itself it delegates the work to isolated context sessions where a fresh agent does the work and returns a summary of the result. Useful when the subtask is self-contained to be delegated: exploration work is a good example that would otherwise clutter the main context. The disadvantage is that the visibility into the subagent's work is lost without analysing its whole session.

### Two more levels: prompt caching and token counting
#### Prompt caching
When you know that parts of your prompt won't be changing, such as the system prompt, the tool definitions, a reference document, you can leverage the cache mechanism provided by the API. When the first request is made a cache prefix is created and all requests that will resend content identical to the one set in the cache will computed at a fraction of the cost. The api allows marking cache breakpoints on the last block you want to be cached by setting the `cache_control` field to `ephemeral` on the last block you want to be cached. Up to 4 of them can be placed.
#### Token counting
There is a dedicated endpoint, `/count_tokens`, that allows you to check the number of tokens you request will consume without running the inference. It can be used during development to check the budged assumptions or in production to avoid errors during requests.

### The three places a RAG path can break
#### Chunking
Small chunks lack the surrounding context. Large chunks dilutes the match with unrelated text. Sentence based or section based with overlapping is a reasonable default. Overlapping is useful because facts that cross a boundary would otherwise be split apart and become difficult to retrieve.
#### Embedding match
It decides which chunks are returned and it's based on a similarity search that retrieves content that is semantically close. A query for a specific identifier can miss the relevant chunk if a more semantically similar result outranks it. This is why a lexical match is sometimes run alongside the semantic one.
#### The assembly trap
The results of a query must reach the model in the structure it expects otherwise the model answers from memory instead of the retrieved text.
#### Paths
The fetch-once path gives you a system you can reason about. You can inspect which chunks were retrieved for a query and test that retrieval directly. The cost is infrastructure as you need to build the index, stored and kept in sync with as the corpus changes. For a stable corpus it's worth it.
The search-across-rounds path removes the infrastructure and staleness problem but it's more expensive in terms of tokens and time per query. It's worth it when the corpus changes frequently or for multi step questions since it's easier to maintain.

### Applying compaction: what gets preserved depends on how you write the summarizer
The `/compact` command decides what to include in the summary. You can give hints with the latest versions.
In the API the server-side compaction will summarize the content when it is configured on the request.
For manual compaction you need to write the summarizer prompt and you determine the style and the content that needs to be preserved especially if you want to make sure task-critical information must be kept. A good initial example might be:
```
summarize the conversation, preserving all file paths modified, all decisions made, and any errors encountered and their resolutions
```

### Subagent handoffs: managing long-horizon tasks
It is a useful technique for multi-step tasks, that exceed token budget and that can be decomposed into multiple scoped tasks that require minimal context and eventually the results of prior steps. Each subagent does its work, returns it to the main agent which then composes the overall result. This adds implementation overheads so using when needed.
Do not use this for tasks that do not go beyond the token usage.

## Building a production agent: the loop, wiring paths. orchestration, and human-in-the-loop

An agent is a multi-step tool-use loop with managed context and a defined goal.
When a model runs across multiple turns, new failures appear and decisions made during single turn tests start to compound. Context fills faster. So before everything a question must be answered.

### Workflow or agent: make this decision before you write the first line
Start with single API call, then a workflow and finally an agent if required.
#### Workflow
- You know the exact number of steps
- Error cost is real and step-level guardrails matter
- Observability with standard tooling is required
- The inputs are well-constrained to a known set
- Every execution of the task follows the same sequence
#### Agent
- You can specify the goal and the tools but not the exact path
- The path through work cannot be enumerated in advance
- Non-determinism is acceptable and the agent's possible actions are constrained by its registered toolset
- User inputs vary unpredictably in content and structure
- The task requires creative sequencing of available tools
- Handling variable inputs that would require many conditional branches in a workflow
- The path can emerge from the model's reasoning over accumulated context.
Agents add uncertainty and complexity in the implementation.

### The agent is the pattern. The wiring path is an implementation choice
An agent is basically a loop that runs requests to the inference model and resolves other issues such as tool execution and handling errors. The wiring path is the way you decide to implement that loop and how much of the infrastructure you want to own:
- Write the loop directly. Full control and responsibility: you run the loop, read the tool blocks, execute the code and append the results to make the api requests. Full maintainance cost so it's better to choose when no existing framework can adapt to your requirements.
- Use the Agent SDK. It runs the loop inside your process but hands to you the tool execution, context management and iteration structure that is already built. Useful when you want to delegate the implementation and maintainance of the loop. context handling, and tool scaffolding to the SDK. It's important to check whether filesystem-based features like Claude.md and skills load in the SDK. They generally need to be specified in the `settingSources` because otherwise the agent will default to only things passed programmatically
- Claude Managed Agents. Anthropic runs the loop and sandbox and your application streams events and results back. You still need to define the model, system prompt, tools, MCP servers and skills once and reference the agent by id. It is useful when you want to avoid building almost everything and you don't want to maintain the infrastructure. This is useful to avoid running long sessions or needing to design a loop that doesn't block parallel work. The down side is that sessions are stateful and stored server-side. This is in public beta.

### Wiring the loop: the four common steps
1. Register tools.
2. Set the system prompt: it's what defines the agent's task, role and scope.
3. Handle to tool use loop: you will need to define what happens when a tool is called and implement it.
4. Define exit conditions: a number of turns, errors and other conditions that stop the loop are all valid but they must be set.

### Human-in-the-loop (HITL): insertion points and when each applies
It is a checkpoint that requires human review or intervention before proceeding. In order to know where to place it is to answer the question the what is worst possible outcome if this step runs without a human check? Possible suggestions:
- Before a destructive tool call (write, delete or send operation) so high risk irreversible actions that can't be undone
- After a planning step: before the executing the plan that the agent created. Medium risk action because it would lead to undesired or wrong outcomes
- On unnexpected output: tool results with the error flag, empty result or a value outside expected bounds. The risk is variable and it's mostly related to failures where a simple retry won't solve it.

### Tool orchestration: over-tooling and under-tooling
The general approach is to start with the minimum required set of tools that could be needed to reach the goal and to start adding them only if gaps are identified.
#### Over-tooling
Too many tools, with overlapping descriptions result in degraded selection from the model.
#### Under-tooling
Not enough tools are provided for the model to complete its goal

### Regulated data constraints set your delivery route and credentials before you write the wiring
Knowing the governing constraint helps determining the client's configuration (region, credentials, endpoint, logs)
#### Attorney-client privilege
Since an end-to-end audit is required, it must be known which endpoint will be hit. This will be used to send sensitive documents and data so the firm must approve every path. It's recommended to use direct API or SDK calls from the firm's application using SSO routed through a firm-approved LLM gateway with full request and response logging. Conversation logging (including tool calls and resutls) must be implemented in the application layer.
#### HIPAA (PHI handling)
Protected health information must be protected and covered by a Business Associate Agreement. It's recommended to use direct API or SDK calls on a BAA-covered configuration. This must be set by Anthropic. Alternatives are AWS Bedrock or GCP Vertex on HIPAA eligible cloud accounts.
#### GDPR and data residency
Data must live and be served from an approved geographic boundary so using a globally available endpoint won't work. It is recommended to use AWS Bedrock or GCP Vertex with the region pinned in the client configuration. Can't use direct Anthropic API since it does not provide data residency in EU.
#### FedRAMP and government
Both development and production must use only government authorized cloud environments due to possible leaks. Use Claude for Government, AWS Bedrock GovCloud, GCP Vertex AI Assured Workloads.
#### Internal data-residency policy
The calls must be configured against a cloud vendor approved by the company so it must be decided internally.

## Choosing the right scope for state that survives sessions
It is the technique that can carry information between different sessions. It decides what an agent knows when a fresh session starts. There must be a compromise between too much memory injected (due to costs) and too little (it brings no benefit)

### Memory patterns and when each is right
This should be chosen when designing the agent rather than defined when needed. Making the wrong choice might imply losing previous learnings or working under pressure. It must take into account the costs, latency and implementation complexity.
#### In-context memory
It lives in the conversation. Zero retrieval cost. Inflates cost as conversation grows. Useful for short sessions that do not need to carry information over. Everything is lost once the session ends.
#### External storage
Written on a database and injected when the session starts or it is requested. Adds implementation complexity and retrieval latency. It's useful when information must survive across sessions or shared across multiple agent instances.
#### Summarized memory
A summary of the previous session is injected in the next one. Lower cost than replaying whole history but loses details. Useful for long-running conversational agents to avoid breaking the context window limits. It requires a well written summarizer prompt.
#### Stateless (No persistent memory)
Nothing is stored or retrieved. Useful when the agents are self sufficient in the execution of a task.

### Skills: reusable instruction sets that load on demand without inflating every session
This is used to carry repeatable instructions across tasks and sessions. It is defined as a markdown file that tells the model how to complete a given task. It is loaded automatically when a request matches its description.
It is made of a frontmatter block with a name and a description and the instructions below it. Only name and descriptions are sent with the first request. They are compared against the new task and the model selects the one that is relevant if any.
Contrary to memory skills are not automatically injected in all of the new sessions.
They are on beta on the Messages API. They require two headers `code-execution-2025-08-25` and `skills-2025-10-02` (It's better to check at build time). They run on inside the code execution container rather than in the calling app environment. This implies the tools and filesystem they can rely on. (Check current rutime path in the docs)
Subagent do not inherit the parent's skills since they start with a clean context. It must be explicitly specified in the subagent's configuration.

#### When to use skills
Full content loads on demand. Low context cost (name + description). It is used for task-specific expertise, domain-specific output, specialized review checklists and workflows that apply to a subset of tasks.
#### When to use memory (Claude.MD)
Loaded on every session. Fixed additional cost per request. Best for project standards, coding conventions, project output format rules, constraints tha hold across all tasks.
#### When to use in-context instructions
Present for every turn within that session. It grows with the session length and dies with it. Useful for short sessions that can fit in the context window such as exploratory owrk and tasks scoped to a single conversation.

## Images, PDFs, and high-volume processing
Multimodal prompts do not come free. Actually the images and files you might attach to a session will be charged even before the prompt is read.

### Images
Images are tokenized based on 28×28 pixel patches. So an image of a given dimension will produce ⌈width / 28⌉ × ⌈height / 28⌉ visual tokens, e.g. a 1000×1000 will result in 36×36=1296 visual tokens. Each model has also a maximum resolution and any bigger resolution will be downsized before being tokenized. But high resolution images can easily consume the window context. Check the [vision page](https://platform.claude.com/docs/en/build-with-claude/vision) for the latest sizes supported by each model. It is important to take this into account when designing the agent since production images might have a huge impact on the budget. Implementing an image resize step might be better from the start.
You can attach images in three different ways:
- `Base64`: an image encoded as a base64 string can be attached easily but it makes the request a lot bigger and it might cause latency issues since it's sent each time you add a message. It might be useful for an one-off image where adding an upload step might just add useless overhead.
- `URL` reference: pass a public URL of the image and the model will fetch it when the request is made. It is limited by the fact that the image must be public so it can't be used for images that is behind an auth wall.
- Files API: the anthropic API has a dedicated endpoint which allows you to upload your files and returns you an id which you can send with your request. Not available on Bedrock or Vertex AI. Since only the id will be sent with your request it reduce the size and latency. Useful for recurring use of a file (multiple turns or sessions) or big files. 

### PDFs
The main difference from images is that the `type` in the block is `document` instead of `image`. It can still be sent the same way: `base64`, `URL` or the files type. You can also send a title attached to it.

### Applying prompting techniques to multimodal inputs
Using vague indications in a multimodal prompt will produce the same bad results as with text with the addition that files, and images in particular, can contain a lot more ambiguities than text. For images for example the objects might be overlapping. These ambiguities must be clarified in the prompt.

### The message batches API: high volume asynchronous processing
If you need to submit the same request for hundreds or thousands of inputs then using the synchronous requests is not recommended. The asynchronous batch api is recommended which can support up to 100 000 requests or a max size of 256 MB. This API returns a batch id and you can poll for its completion status. The tradeoff is latency so it can take an unnexpected amount of time, maximum 24 hours.
#### Synchronous API
User uploads a photo for immediate classification. The request requires an immediate response.
A chatbot generates a reply to a user's message. Once again the user is expecting an immediate response.
#### Message Batches API
A nightly pipeline to classify 5000 records. Latency is not a constraint and this leverages a lower cost.
An evals run for a new prompt with 2000 examples. It's an offline task.

## Glossary

### Context window
The total number of tokens a model can process in a single request, including the system prompt, conversation history, tool definitions, tool results, and the model's own output. When the running total reaches the limit, earlier content must be removed or summarized before new content can be added.

### HITL
Human-in-the-loop refers to inserting a human review or approval step into an automated process before consequential action is taken.

### State
State is the information an agent carries between turns: the conversation so far, what the user asked for, results from earlier tool calls.

### Stop_reason
A field in the API response that tells your code why the model stopped generating. The two values most relevant to agentic loops are end_turn, which means Claude has finished and is not requesting any further action, and tool_use, which means Claude has issued one or more tool_use blocks and is waiting for results before continuing.

### Subagent
A separate agent instance spun up by an orchestrating agent to handle a discrete subtask. Subagents do not inherit conversation history, skills, or context from the parent session, each starts clean and must be configured explicitly with the instructions and tools it needs. Results are returned to the orchestrator, which incorporates them into the broader task.

### Token
The unit Claude uses to measure and process text. The characters-per-token average depends on the tokenizer of the model at hand and differs between model generations. Treat any chars-per-token rule of thumb as model-dependent and confirm current tokenizer behavior at build time. Tokens are consumed by everything in the context window: prompts, responses, tool schemas, and tool results. They are the basis for both pricing and context budget calculations.

### Tool use block
A content block returned by the assistant when Claude wants to call a function. Contains the tool name, a unique ID, and the input arguments Claude wants passed to your code. Every tool_use block must be answered by a matching tool_result block in the immediately following user turn, with the same ID preserved exactly.


