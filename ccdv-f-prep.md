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


# Claude Code, MCP & Integration

The main problem that this problem tries to solve is to how to make the code running on your local machine work in production or on someone else's machine. It teaches how to correctly configure claude so that permissions don't break, how to not leak credentials, how scripts can be correctly identified.

## Claude Code agent loop, permission modes, settings, and where a human gate goes

Claude Code works the same way it was described in the previous module but adds an additional layer. A permission system that gates every action the agent wants to take.

### How Claude Code works through a task: explore plan and code
When asked to make a change, Claude Code does not immediately makes changes. It firsts explores, reading the code base and relevant files, it plans, which means that it puts together the collected information and tries to determine what to do, it presents the plan to the user for review and approval and only if passes the human gate it executes the changes. The plan mode helps the changes to be more efficient and it blocks claude from making any changes.

### Permission modes: approvals, gates, and constraints
The permission modes determine how often Claude Code will stop to ask for confirmation.
#### default
Auto approves reads. Almost all file edits and shell commands require confirmation. It is safe but slow on trusted work.
#### acceptEdits
Auto approves reads, file edits, and common filesystem commands (`mkdir`, `touch`, `rm`, `rmdir`, `mv`, `cp`, and `sed`) in the working directory, and writes to protected paths. It still gates other shell commands and writes outside the working directory. It is useful for the trusted local work. Not appropriate if the agent must run scripts.
#### plan
Auto approves reads only. It gates all edits and shell commands until plan is approved. Useful for reasearch and proposals. Makes no edits. Useful for exploration of unfamiliar code bases.
#### auto
Auto approves everything but after a separate classifier reviews the action and if needed escalates it to the user especially for things out of the request reqiurements, that targets unknown infrastructure, or looks malicious. It gates production deploys and migrations, mass deletes, credential exfiltration, and force-push to main are blocked by default. It is risky although reduces prompts.
#### dontAsk
Auto approves only tools you pre-approved in an allow rule plus read-only commands. Auto-denies everything else so it gates even calls to tools not on the allow list. It is useful for locked-down CI and scripts. It introduces friction on local interactive work.
#### bypassPermissions
Auto approves all tool calls. No confirmation prompts. Standard permission checks are bypassed. Only catastrophic delete commands still trigger a last-resort prompt. Used only in isolated containers or VM where the environment is disposable.

### Where does the configuration live and who it applies to
#### User level
`~/.claude/settings.json` Applies to every project.
#### Project level
`.claude/settings.json`, committed to the repo. Applies when the working directory is the repo. Useful to share with the team (allow/deny rules, conventions).
#### Local project level
`claude/settings.local.json` Personal overrides for a project and git ignored.
#### Enterprise level
`managed-settings.json` set by admins. Cannot be overridden by users or project files. It's for the whole organization and useful for security controls such as denying edits to environment files or blocking shell commands across all projects.

### Where a human still has to look: placing the review gate by worst case cost
You should always decide whether to put a human gate is to answer the question: "what is the worst outcome that could come out of this action?". You let pass things with a small cost but the higher the cost the better to introduce a HITL. Do not gate format fixing or working directory edits. Gate actions that are hard to undo, edits outside of the working directory or edits to security-relevant or protected file. The agent should never be the only gate for sensitive code. 
Permission mode and gates are the same thign from two perspective: permission mode is what allow during a session, gates are when you want to override that for specific scenarios. 

## Durable project context with CLAUDE.md, rules files, hooks, and subagents
These are elements that allow to control better the context and the execution of the sessions.

### CLAUDE.md
It's a file that can be placed at the root of your project and it will be added to all of the prompts when working in that directory. It should contain project conventions and constraints. The `/init` command scans your codebase and generates a starter files. You can refine it and add your own instructions or requirements: testing commands, framework conventions. Be careful about the size as it will consume the context window.

### Rules instruction files: scoping guidance to where it applies
While the `CLAUDE.md` file is context that is applied on every prompt, there might be cases where a set of instructions should be applied only when working on specific. This is what rules are for. They are placed in the project's root under `.claude/rules` folder. They are markdown files where the rules, instructions, or conventions are specified. They must contain a YAML formatter that specifies the path patterns to which the rules apply to. The structure inside the `.claude/rules` folder is purely organizational and has no functional meaning.
```
---
paths:
 - "src/db/**/*.sql"
---
```

### Hooks: running your own scripts at fixed points in the lifecycle
A hook is an action you want the agent to deterministically execute under certain scenarios or conditions. One example is that you want an agent to run the prettier everytime it edits a file. Adding it to CLAUDE.md or having a rule for it might not be sufficient since the agent might ignore sometimes. Creating a hook that runs a command, executes a command or even a separate claude session is the right approach. They are defined inside the settings file and configured with the `/hooks` command. They are bound to specific events in the agent's lifecycle and optionally can be matched to certain tool types or commands when the event fires.
#### PreToolUse
Fired before using a tool, it can examine the tool type and its arguments and can either approve the tool execution or block it (exit with code 2 and put the error on the `stderr`).
#### PostToolUse
Fired after a tool is executed. It sees the result of the tool. This is useful for automated side effects such a formatting the code, triggering tests or audit logging the action.
#### UserPromptSubmit
Runs when prompt is submitted but before being processed by the model. Useful to inject context or validate the request.
#### Stop
Runs when the model finished processing. Useful for notifications, cleanup or committing the audit log.
#### Notifications
Notifications are sent when Claude Code needs permission to use a tool or Claude Code has been idle for 60 seconds. Use it to route those signals to an external channel or logging system
#### SessionStart
Runs when a session starts or resumes. Use it to initialize state, validate environment variables or confirm required services are reachable before the agent begins to work.
#### SessionEnd
Runs when a session end. Use it for teardown tasks, final audit writes, or notifications that the session has closed.

### Subagents: delegating work to an isolated context
It is a separate and isolated (doesn't have the main session's history) session to which some work is being delegated, and which returns the output to the main session when it finishes. You can define your own agents and specify them in the `.claude/agents` folder. They do not have preloaded skills unless you specify it in the configuration. There are predefined claude code agents such as the Explore and Plan which skip Claude.md and git status to keep research cheap and fast. The General-purpose subagent does load them instead. 

## Packaging a workflow as a plugin:
The previous mechanisms are used to give claude durable context and enforce behaviour. They live in the `.claude` folder of your project and committed to the remote repository. But what if we want to share a workflow with other people?

### Skills are reusable workflows that the agent loads on demand
A skill is a markdown file (`SKILL.md`) placed in the `.claude/skills` folder which generally contains the steps of a workflow that the agent must follow in order to achieve a goal. They contain a front matter that allows the agent to understand when the skill should be loaded and used. It can be setup through all the variants of the agent.
#### Claude Code
Put it in the `.claude/skills` folder. Loads on a description match or invoked by name.
It runs into your terminal session, against your local files, under active permission mode and deny rules.
It's filesystem-based and governed by the settings layer.
#### Messages API
Sent with the request. Requires code-execution and skills beta header.
It runs inside Anthropic's code execution container. The skill's filesystem and tool access are whatever the container provides.
The skill shouldn't imply that local files or local tools are available on the container or it will fail at run time.
#### Agent SDK
Loaded when the SDK runs but whether filesystem settings load is controlled by the `settingSources` configuration. Explicitly specify whatever you want to make available to it.
It runs in the process the SDK runs, which is your environment limited by the configuration.
Skills that worked in Claude Code don't necessarily work inside the SDK because of missing `settingSources`.
#### Claude Managed Agents
Defined as an API resource with the environment's settings (model, system prompt, tools, MCP servers and skills). They are loaded server side. Not related to your filesystem.
It runs inside Anthropic's sandbox. You application sends and receives events so the skill has access only to what the managed sandbox provides.
It's in public beta and requires the `managed-agents-2026-04-01` beta header. All sessions are stored server-side. Skills are attached when the agent is defined.

### Three portability rules
- Description is what helps the agent choose the skill so it must be precise and identify with the task it solves.
- Local filesystem and local tools should not be part of the skill.
- Subagent don't inherit skills. You need to list them explictly for them.

Skills are useful for a task-specific procedure. You must take into account that it might run on different environments or sandboxes. For instructions that apply to all sessions use CLAUDE.md

### Giving a workflow and explicit entry-point
In claude code you can trigger directly a skill by using `/skill-name` (same as for commands but they are deprecated). You can put `disable-model-invocation: true` in the front matter if you don't want the agent to invoke it by itself. Plugin commands are namespaced automatically with the plugin's name so for example a command called `run-tests` under the `payments` plugin can be invoked with `/payments:run-tests`. This allows `run-tests` to be part of different plugins and distinguish them.

### The packaging layer that makes a setup installable
**Plugin**: a bundle of skills, hooks, subagents, and MCP servers. They can be distributed through a marketplace which can be created through a GitHub repository. With `/plugin marketplace add <owner/repo>` you can add a marketplace to Claude Code. Plugin replaces manual setup. A plugin places skills in `skills` directory and hooks, subagents, and settings go in their respective locations.
Enterprise admins can also use plugins to install them on the personnel's machines. It can allow or deny which ones can be installed as well. You can push a plugin without personnel needing to run the install command by pairing the allowlist with the `extraKnownMarketplaces` in the settings. 

### Decisions
- Skills are a procedure for a task matched by its description. It's for an individual or team. Use it when you want a procedure to reach the context only when actually needed. Examples: PR review, deployment checklist.
- Custom commands are a named shortcut that starts a procedure. It's for developers who want a predictable entry point for the task. Use it when the procedure has a clear name and you want to invoke directly.
- Plugins are a bundle of skills, hooks, subagents, and MCP servers. It's for a team which wants to share the setup easily. Use it when you want to facilate sharing a working setup for multiple users.

### Cost - Complexity - Risk
#### Cost
Skills add to the context. Plugins add installation and maintanence overhead.
#### Complexity
Plugins should avoid absolute paths as they will break on other machines. Any path or environment assumption must be avoided.
#### Risk
It is easy to forget to include in the bundle configuration or environment variables that are available only locally. It's the same for hooks or skills. The bundle must be self sufficient.

## Building and configuring an MCP server: transport, scope, and the GitHub server

An MCP server is the layer that exposes tools to Claude from outside your codebase. They are ran on the server.

### What is an MCP server and why is it different from wiring a tool directly?
Defining a tool into your own application code implies you are responsible for the implementation and maintainance. MCP separates tool definitions from individual applications and makes them easily shareable. It's a process that exposes tools, resources and prompts that MCP clients cant use.
#### Resource
It's data that can be read from the server. You can fetch it through its address which can be either direct `/documents` or templated (with parameters) `/documents/:id`. Reach for a resource when you want to add data to your context but you don't want to wast a tool call on it.
#### Prompt
Pre-written instruction template the client can consume. It's use to share a prompt that is well written and evaled so it produces better results that what an average would be able to write.

### Transport
This is the communication layer between the client and the server
#### stdio
It can be used only when client and server are running on the same machine. Since the client runs the server as a sub process it can send events on the server's input and read results from the server's output.
#### HTTP
It makes the tools available to any remote client through the classic HTTP protocol. You must provide a URL when the client wants to connect to it. Useful for teams or publicly available tools. 
#### SSE (deprecated)
Superseded by HTTP it was used to communicate through events with the server. It still needed an URL.

### Context cost
Tools available on an MCP server will be generally added to the context of the since the first request. Adding many MCP servers can generate costs. There are alternatives that allow for discovery before loading them all or you can allow or deny specific tools as well. Up to 10% of the context tools will be loaded by default.

### Prompt caching: paying once for reusable requests
Both MCP and long sessions expose one common problem. You are paying for a lot of repeated information. The alternative to this is to enable prompt caching which reduces the cost when part of a request does not change with time. For example tools or system prompts will repeat for all of your requests. These will be written with the first request as a prefix. The following requests will be reusing that so they will be more cheap.
You can set caching breakpoints although how you do it differs on how you are working. With the Messages API you add a `cache_control` field set to `ephemeral` to the last block you want to be cached for example.
The cache has a time limit. The default is 5 minutes. You can set to 1 hour using the `ttl` set to `1h` on the breakpoint. This is useful for the situations where the tasks require longer breaks between requests. It applies only above a minimum token threshold (1024)

### Retrieval-augmented generation: how Claude pulls in only the knowledge a request needs
It is a technique used to avoid overloading the context, when you need documents to be added to the context but selectively based on the type of task. Material is stored outside the context window and finds the parts that are most relevant to the current request.
#### Classical RAG
Source material gets chunked, converted into a set of numbers (embedding) and stored into an indexed database. When information is needed the request is also embedded and the stored information is returned based on similarity of the embedding.
#### Agentic search
It does not require indexing because the agent will go look through the live sources and retrieve the information most relevant. Agentic search is similar to how MCP are discovered instead of all being loaded upfront. Claude Projects works in the same way as it surfaces only relevant information.

In order to understanf which to use consider:
- How it scales. You must build it in such a way that as the knowledge base grows, your requests will still retrieve the same slices relevant to a given question. The source grows but the request stays the same.
- It's only good as what it finds. The model reasons over the slice it receives so there must be an effective way to identify relevant information. For example having files with vague names won't be useful (`notes_final_v3.pdf`). Descriptive names help (`Q3 refund policy, updated August 2024`). Grouping related files also helps.

### Configuration scope: who loads the server
#### Local
Stores the server config in the projects `.claude.json` under the project's path. Only applies to a project. It's the correct path for something you are not ready to commit to the repository or for tooling that only makes sense in a specific project.
#### User scope
Stored in the personal Claude settings. It's personal. Not shared in the repo. E.g. local database tool or a script you personally rely on.
#### Project scope
Stored in the `.mcp.json` file at the root of the repository. Everyone cloning the repo will be able to use it. Useful when needing to share it with the team. Do not commit credentials if authenticated. For a stdio server the configuration stores the command so everyone using it will need to have the runtime environment (e.g. Node) installed locally.
#### Enterprise scope
It's managed configuration controlled by an admin. They can be pushed to all personnel without individual configuration steps. Useful for shared internal services, security tooling, or any server that must be present across the organization and cannot be left to individual developers to configure.

### Permission rules that target a single MCP tool, not the whole server
You can apply permission rules to individual mcp tools. In order to that you must use the `mcp__server__tool` convention to target a specific tool. Therefore you could allow the `mcp__github__create_issue` tool to run without a confirmation. You could also deny write tools and allow read ones. A deny on a tool overrides an allow on the server. At the same time, if you're using the API MCP connector you can enable whether the agent sees or not a tool through the `mcp_toolset` and the `enabled` flag. You can still establish permissions on the enabled tools. While the enabled flag is a context-cost and scope control, the permission is a governance control.

### MCP setup reference
- Context: Personal local tool
 - Transport: stdio
 - Scope: local
 - Config location: `~/.claude.json`
 - Secrets handling: Env variables, never in config
- Context: shared team server
 - Transport: http
 - Scope: Project (`.mcp.json`)
 - Config location: `.mcp.json`
 - Secrets handling: OAuth or env variables. Don't commit API keys to repo
- Context: Personal experiment
 - Transport: stdio or HTTP
 - Scope: Local
 - Config location: personal claude settings
 - Secrets handling: environment variables only
- Context: organization-wide deployment
 - Transport: HTTP
 - Scope: enterprise
 - Config location: managed-settings (admin controlled)
 - Secrets handling: secrets managed by admin. Config locked to prevent override.

### Cost - Complexity - Risk
#### Cost
MCP servers add tools to the context window and makes the request larger. Load the ones you need for the task.
#### Complexity
Transport and scope are independent decisions but they interact. stdio can't be a project-scoped because it runs only on one machine. Match transport to where the server runs.
#### Risk
Never commit API keys in the `.mcp.json`. 

#### Handles well
A reusable integration you want to use across multiple agents and sessions, share with teams and that is stable to maintain as a separate process.
#### Adds cost or complexity
Careful for secrets management. MCP servers are a new place where secrets could be shared inappropriately. 
#### Use a different approach
For a one-off task the tool can live in the codebase. For things that are not reusable. Avoid the cost of maintainance of an MCP server for something used by asingle app or person.

## Connecting Claude to enterprise systems and authenticating it securely

This is about an integration that needs to work in a regulated environment, the identity, secret-handling, and data-residency that are required for a production deployment.

### Why enterprise integration is different from a working prototype
Relevant questions for production deployments:
- Who is the model acting as?
- Is that identity auditable?
- What data can it access and does that data leave the organization?
- Can an admin lock the configs so that no individual developer can change the auth setup?
- Can the access be logged in a way that satisfies a compliance audit?

### Authentication patterns by service type
Crendentials should never travel with the configuration referencing it, only a variable reference which lives in the environment or in a secret store. Store service-account keys in a secret manager, rotate them on schedule or in case of a leak. 
#### Remote services with user identity
OAuth. Client initiates a browser based sign-in flow. User approves. Token is issued and stored. No manual steps handling the token. It is the expected pattern for cloud services,SaaS tools, and any integration where the user's identity is part of the authorization model.
#### Remote services with service identity
API keys passed through environment variables. Never to be committed. Lives in the environment at the point of execution. For a CI pipeline, it is injected as a secret by the runner.
#### Local services with file-system access
stio transport with no auth. Security boundary is the filesystem permission model. A denying rule is the governance layer.

### Managing the secret after authentication: storage, rotation, and separation from config
#### Separation
A credential never travels with the config that uses. It is referenced through a variable. Configurations are generally committed, shared, and cloned and a credential committed will live in the history even after being overwritten.
#### Storage
Environment variables are a good choice when the value lives on a single machine. Like a developer's machine or a CI pipeline. It is injected ar runtime and it's not written on disk.
For a value shared between people or machines then a secret store is better. It is a managed service that holds and centralizes the value. It's easier to rotate it and records who read it. It can be audited
#### Rotation
A credential should be replaced on a new one on a regular basis. It should also be done in case of any possibility of exposure. This is why it is important not to put it in the code. Switching a credential in the code is very complicated while storing in a secret manager or injecting it in an environment variable is a lot easier.
Additionally if the credential is scoped to the narrowest access and keeping a record of which services use which credential makes rotating easier.

### What regulated industries add on top of working authentication
In case of more regulated industries such as financial or healthcare there are more issues to solve. Where is the data processes, how access is logged and whether configurations can be locked by an admin. This is why enterprise managed configuration are a good solution for such cases. An admin configured setting can't be overwritten by the personnel.
Hooks can answer the logging questions. In particular for the logging question since a hook fires deterministically.
Data residency can be answered through a server configured with an HTTP endpoint specific for each region which combined with a platform deployment that pins processing to that region gives the a compliance reviewer the answer to where the data lives, goes and it's being processed.

### Code modernization: applying the full module to legacy change
Rewriting a legacy codebase is a good example where all the tools from the module can be applied. You use plan to figure out what the changes need to be and build confidence on how the agent will be acting giving that it's in read-only mode. Review the proposed changes in order to search for possible issues. You can then set hooks to avoid that certain files or paths should be modified. Use CLAUDE.md to enforce conventions that you want to be applied to the new code.
For modernization work the following questions should be used as a reference:
- What is the blast radius of a change? What could go wrong
- How are changes audited? Is there any audit trail that needs to be implemented?
- Who approves the changes before the next one begins?

### The authentication and integration checklist
- Service type: remote with user identity (SaaS, cloud)
 - Auth method: OAuth
 - Where secrets live: token issued by OAuth provider and stored by client
 - What gets logged: PostToolUse for audit
 - Who can lock the config: admin via enterprise setting
- Service type: remote with service identity
 - Auth method: API key
 - Where secrets live: environment variable
 - What gets logged: PostToolUse for audit
 - Who can lock the config: admin via enterprise setting
- Service type: Local
 - Auth method: filesystem permission
 - Where secrets live: No credential needed. Deny rules enforce path
 - What gets logged: PostToolUse for audit
 - Who can lock the config: deny rules in enterprise managed settings
 
### Cost - Complexity - Risk
#### Cost
OAuth is a step per user. API key involves rotation and audit logging through PostToolUse hooks.
#### Complexity
Regulated environments are much more restricted than development. They need to be considered when scoping the work.
#### Risk
Hardcoded credentials, no audit log, and no central locking mechanism will not pass a regulatory review.

### Takeaways
#### Permission mode is a risk decision, not a speed decision
Claude Code gives you modes ranging from prompt-before-everything to prompt-for-nothing. Permission mode should match the risk profile of the work and environment, not the preference for fewer prompts. A bypass mode on a developer workstation against a live codebase removes every checkpoint between the agent and your files. A deny rule on the path that must not be touched, set at the project or enterprise level, covers the gap that a mode alone does not.
#### An AI code review gives you a set of findings to triage, not a verdict to apply
Trust the findings the reviewer can prove from the diff in front of it, like a missing null check or an unclosed resource, and confirm them on the lines it cites. Treat any claim about runtime behavior or another system as a hypothesis to test, because the reviewer made that claim without the evidence that would prove it. Put the human gate at the point where a finding turns into an action that’s hard to reverse and raise the reviewer’s accuracy by giving it the conventions it would otherwise have to guess at.
#### A skill is portable, but “runs everywhere” is something you design for
The same SKILL.md can run in Claude Code, on the Messages API, and through the Agent SDK, but each one loads and sandboxes it differently: filesystem discovery in Claude Code, beta headers and a code execution container on the API, and settingSources on the SDK. A skill scoped to a clear description and free of local-environment assumptions ports cleanly; one that assumes the terminal it was written in does not. In every runtime, subagents start clean: they do not automatically preload skills.
#### Durable context requires the right mechanism for each concern
CLAUDE.md is the session-persistent project memory, but it dilutes with size. Rules files scope guidance to where it applies. Hooks enforce guardrails deterministically, not probabilistically. Subagents keep exploration work out of the main context. These four mechanisms each solve a different problem, so forcing all of them into CLAUDE.md produces a single file that is harder to maintain and easier to ignore
#### A shareable setup requires portable components
A plugin that references an absolute path to the author’s home directory will install on one machine and fail on all others. Skills, hooks, and plugin components that will be shared must reference paths relative to the project root, and any environment variable requirement must be documented or validated at install time. Test the install from a clean machine before distributing.
#### Transport and scope are independent decisions with dependent consequences
stdio is for servers that run on your machine. HTTP is for anything hosted remotely or accessed by multiple developers. Local scope keeps a server personal; project scope shares it with the repo via .mcp.json. The combination must match the deployment intent: a shared team server requires HTTP transport and project or enterprise scope. A stdio server in .mcp.json is a configuration that looks shareable but is not.
#### Enterprise integration requires identifying the security requirements before deployment.
A regulated customer asks about identity, data residency, access logging, and configuration control. The answers come from OAuth for user-identity services, environment variables for service credentials, PostToolUse hooks for audit logging, and enterprise managed settings for configuration lock. None of these is hard to implement, but all of them are hard to retrofit after a production deployment has failed a security review.

# Production engineering, evals, and security

An agent running in production might be exposed to edge cases that are hard to predict which aren't necessarily related to how the application implemented the agent. Rate limits, dangerous prompts, costs, latency and reliability are all elements that will be presented in this module.

## Defining done before you ship: evals and a calibrated judge

Quick tests in a development environment isn't the right metric for defining success. Those tests might be a good intuition but a reliable method to judge the quality of your agent can be achieved through evals.

### Write the design document that states what's done, safe, and affordable
A design document contains the most valuable information to be decided before even starting the implementation. It is useful because once you write the code you can check it against the document you wrote to see if it respects your standards.
#### Success criteria
The desired outcomes of the feature. They are the cases to be used for your evals. It should contain the output for representative cases. 
#### Failure handling
It's a list of possible failures and the way they are supposed to be handled. Which ones are retriable and which ones should terminate the agent. This will guide you to determine what the user will see when they happen.
#### Cost and latency budget
You need to specify the minimum level of optimization you need for your system which is your latency target and the reliabilty constraint. At the same time you must a hard stop in terms of costs, both on a per-request or a monthly basis. 
#### Trust boundary
You need to create a least privilege system. Set what your agent can read and access and what it's allowed to do. Beware of what someone else could feed into your system. 

### An eval is the test set that defines what a feature must do before it ships
It is built by defining a set of inputs and for each of them an expected behavior. As you implement the feature you start running the cases and compare the results with the expectations. As you work iteratively on the feature you run the cases and the grades. By doing that you can understand what works vs what breaks the system. So you can understand the changes that improve your results whether it's the prompt, the model, or the tools.

### Matching the grading method to the shape of the output
There are three ways to determine the success of an agent and it depends on the output.
#### Exact or string match
This can work only when the output can only have one form. For example a classifier that must return a label or a known value. It catches a wrong answer only when there is only one correct answer. It's very fragile because paraphrase or reordering give false negatives.
#### Code-graded checks
This works when a function can validate the output, i.e. when it satisfies a rule. Valid JSON, compiling code, numbers in range, validation schema checks. It still doesn't provide insights about the content.
#### LLM-as-judge
When the result is a text it's useless to match against an exact form or validate against a schema. You need another model to which you give the input, output and the expectation and the model should return a grade and a reasoning. The model will look for meaning in the answer. It can catch faithfullness, instruction following, completeness, and tone. IT's noisy and costly and only after calibrating the evals you can trust the results.
#### Practical example
An agent must return a JSON array of 3 recommended travel destinations with a reasoning. Comparing the exact string would not make sense because the destinations can be returned in a different order. Validating only the structure would be partially correct since it can check there are 3 of them and that the reasoning is not an empty string. If you want to also know if the reasoning makes sense you need a second model call as the judge. 

### Building and calibrating the judge so its scores are defensible
It is fundamental to calibrate the judge so that its outputs can be trustworthy. In order to do that you can
- ask the judge to provide strenghts, weaknesses, and a reasoning along with the result
- prepare a set of inputs, a human should be evaluating the results for each case and then compare it with the ones from the judge. If they disagree often then the judge needs better calibration
#### Handles well
Assigns a score to the agent's output and can help identify how to improve it or what changes broke it.
#### Adds cost or complexity
It's effort to invest right up-front.
#### Use a different approach
For a single-fixed format outpu a code check alone is enough. Don't use the judge.

### Coverage matters more than perfection
It's better to have 20 cases that include irregular edge inputs rather than 3 carefully chosen cases. The former will have a better chance of catching regressions. You can use Claude to generate more cases based on an initial labeled set.
Evals can also be used to understand what is the right approach when trying to fix an issue with an agent. But it must be an incremental approach. Apply one possible technique, run the eval and check the results. Do not change the prompt, add examples, format the output or change the model all at the same time before running the evals as this won't be telling you which fix actually works.

## Testing and tracing
Evals tell you when there might be a failure but it doesn't tell you the cause or when it happened.

### Various test levels, each catching a failure the others miss
A test is only useful if you know which failures it identifies.
#### Unit test
Isolates one function (parser, tool wrapper). It tells you a piece behaves. Can't catch how components fit together.
#### Functional test
It's a schema validation. Checks the shape, not the content. Can't catch failures in the system around that single call.
#### Integration test
It verifies the connection between two components. If the output of the first is correctly feeded into the second. You can check the components on their own but their communication might be broken. Can't catch whole flow behavior
#### End-to-end
It runs the whole flow the way a user would do. From input to output. Can't catch where exactly the break is.

### Tracing: finding the source of failure
It records every step of the process: prompt, tool calls, intermediate outputs and the timing. It's a timeline of the run and it can help you identify the step that caused the error, even in the evals.

### Routing between the two approaches so you pay for iteration only when you need it
When using RAG you don't need to choose only one approach. You can first try to figure out what you need to do by using a classification step. Then based on the type of search you can use a fetch-once path for a lookup or an agentic search for a multi-step path. The router can be a small LLM call which is far more economic than wasting tokens on an iterative agentic search.


### Recap
#### Handles well
Localizes a failure to a step and matches each test to a break it can see.
#### Adds cost and complexity
Tracing and test levels are infra you build and maintain
#### Use a different approach
For a single-fact lookup in a stable corpus, fetch-once retrieval beats iterative search

## Surviving production failure: tool errors
When running in production a system might experience unexpected errors so a resilient one handles them gracefully.

### Every failure starts with one question: is it retriable or terminal?
#### Retriable
A failure that can be solved by making the same request again at a later time. Examples are rate-limit response (429), timeouts(408, 504), overload (529), generic server error (500), or transient (502, 503). 5XX are generally retryable because they are on anthropic's side.
#### Terminal
It's an error that time can't fix. They represent an issue with the request itself. They are in the 4xx range: bad request(400), auth failure(401), payment issues (402), forbidden access (404), resource not found (404). You should rather terminate the flow and inform the user.

Even some of the mentioned errors might actually sit on the line. A timeout error could be caused by some network issues or a client not waiting enough. A repeated timeout issue might be due to a request that is too big. When uncertain treat errors as terminal.

### The SDK already retries some failures, so know what it covers before you write your own
Some the methods provided methods in the SDK are already wrapped by a retry mechanism and swallows transient failures with progressive retry delays. You should check the documentation before wrapping your calls with retries as it increases the number of attempts made to an endpoint which might cause rate-limiting issues and adds unnecesary complexity to the code. If you want to implement it yourself you can disable automatic retries in the sdk.
The API returns headers indicating after how long you can retry a request in case of rate limiting issues. You can still implement your own backoff but use it as a fallback in case the header is not returned.

### Tool errors must come back to Claude explicitly rather than dropped
When your code executes a tool it should return the `is_error` flag set to `true` to inform the model that there has been an error so that the model can try to fix that tool call. Not returning the flag but an empty response instead might deviate the reasoning of the model which might interpret it as a successful call that will have consequences on the next loop turns. 

### Error decision guide
#### Rate limit (429)
- Retriable
- Backoff strategy: exponential backfoff with jitter, honor retry-after, capped attempts
- Fallback behaviour: after the cap, raise a clean error or route to a cached or simpler result.
#### Overloaded (529)
- Retriable
- Backoff strategy: regular, it's a problem on Anthropic's side, not a rate-limit signal.
- Fallback behaviour: alternative path or return a gracefull error when persisting.
#### Bad request (400)
- Fail fast
- Backoff strategy: no retry. It will always fail.
- Fallback behaviour: Fix or reject the input and surface the error to the caller.
#### Tool result error
- It depends on the tool whether it's retriable.
- Backfoff strategy: Retry only if the cause is transient.
- Fallback behaviour: return the `is_error` flag set to `true` so that the model is informed.
#### Refusal (200, `stop_reason: "refusal"`)
- Fail fast
- Backoff strategy: no retry. The model made a content decision, not a transient error.
- Fallback behaviour: Raise the refusal to the caller. Log it. Do not silently retry or treat it as valid input.

### Recap
#### Handles well
Keeps one bad response from cascading into an outage by handling each failure by name.
#### Adds cost and complexity
You add code for each possible error so it's a maintainance burden.
#### Use a different approach
Do not retry terminal errors. A 400 just wastes the retry budget.


## Model selection in production
While cost management optmizes spend within a model, model selection determines the baseline that optimization works from.

### The model family and its capability tiers
- Fable, the most capable
- Opus handles demanding work.
- Sonnet is the balanced default
- Haiku is built for speed and cost efficiency.
The same prompt can be sent to each one of them and changing the model does not imply changing the code.

### The latency, cost, and quality trade-off
Higher end model adds to the cost and to the latency but its reasoning might improve the results and get you a lower number of turns for complex tasks.
A lower end model might be cheaper and faster but it might make more mistakes on a more difficult task.
The right choice depends on the task and the expected quality.

### Routing: a default model plus an override on a task signal
Not all the requests need to be treated but the model could be chosen based on a router. Most of requests can be sent to a default model but you could try to identify if a request should be treated with a cheaper or more expensive model. Use task type, input length or a difficulty classification to determine that.

### When to step up and when to step down
Evals can also help you determine the model. If the current model is constantly failing on the hardest cases and your agent needs to pass them use a higher end model. If lowering a tier still holds an acceptable baseline then it's safe to use a cheaper model.

### Recap
#### Handles well
Matching each workload to the cheapest model that meets its quality bar measured on an eval rather than assumed.
#### Adds cost or complexity
Routing adds a classification step and a second model path to maintain.
#### Use a different approach
For uniform traffic at one quality bar, pin a single model and skip the router.

## Keeping cost, latency, and reliability in budget across agents

Reliability is just a factor in building an agent. Then you need to make it affordable.

### Cost and latency are invisible in development but decisive in production
Observability is not a step to be added later in development but rather something to be thought off from the start. Make a wrapper for the calls and add a log for each one of them with the following information:
- latency
- input tokens
- output tokens
In such a manner the bill won't surprise you. You will be able to understand which is the most expensive or the longest step in your agent flow by combining the trace with the per-call timing. It will help you understand how to optimize it. 

### The levers that affect the budget
#### Model selection
Smaller model will cut cost and latency. Use bigger ones just for more complicated tasks.
#### Prompt and context size
When possible trim prompts and tool outputs to reduce cost. Limit the number of tools and MCPs. 
#### Number of tool calls
Each tool call adds to cost and latency. Figure out if they are all necessary.
#### Streamed or batched calls
Streaming improves latency for user-facing features. Prompt caching reduces cost. For long jobs use the batches API
#### Streaming with tool use
It requires additional complexity as you will need to wait for all the events before having a complete block. Partial input for a tool might compromise the session.

### Prompt caching: reusing the work already done on a stable prefix
When making many similar requests prompt caching can help reducing the costs. The caching prefix is set at the beginning of a request and reused later. It can be:
- automatic: you set a flag at the beginning of the request and the system sets the remaining breakpoints by itself.
- explicit: you decide which are the blocks that need caching and you set the markers on the ones you want. 
The components worth caching are the ones that won't change: system prompt, large tool schemas. User messages change everytime.
Choosing the ttl is also a factor as cache writes have different prices (billed at a premium over base input tokens):
- 5 min costs 1.25x
- 1 hour costs 2x
Cache reads cost a fraction of standard input: 0.1x. Economic works when reads outnumber writes.
Three properties help deciding whether caching helps with a workload:
1. Content identity. Everything before the breakpoint must be the same, word by word.
2. Recurrence. The same content must be sent in a request frequently. Below the ttl of either 5 minutes or 1 hour, which is more expensive.
3. Length. The caching prefix must reach a minimum length of 1024 tokens, otherwise caching won't be used.
Caching assumes that the cached content is still correct on the later request. If the prefix needs to reflect data that can change, the cache holds a version that may be stale for as long as 

### The Batches API: trading latency for a lower bill
It is useful for jobs which don't need an immediate answer. They are jobs that can wait up to 24 hours to be executed. They are charged less. Can't be used for user facing features. It is used for high volume as well. It can be combined with prompt caching to save even more. The submitted requests should all have the same system prompt and tool definitions to leverage the latter.

### Multi-agent orchestration as a deliberate tradeoff
The orchestrator-worker pattern is achieved when splitting a big problem into multiple small independent tasks that can be launched in parallel. This increases particularly the costs. Anthropic estimates that it's 15x more expensive than a task executed by a single agent. The benefit is that the orchestrator context is not filled up. Useful for parallel reasearch. Workers make the research and they return a summary of it to the orchestrator. It can be useful to use smaller models as workers. It is not useful for tightly coupled tasks (i.e. coding). There is no parallelization if one task depends on the result of another as the parallelization can't be achieved.
The last consequence to be aware is that orchestrator-workers pattern increases the number of points of failure which means that you must consider error handling, either retriable or terminal for all agents. Misbehaviour compounds. 

### Reliability has a floor you tune with cost
Budget is defined by both cost and reliability. The latter establishes a baseline below which the cost should not go. You need to define a retry budget and a latency ceiling. The tune cost above it. A higher bill is easier to defend with a reliable system. You should not save money by reducing the retry budget because it will pushes the failure below the acceptable floor. You can save money by using a smaller budget if it keeps the latency and failure rate acceptable.
You should always set the reliabilty floor first because cost and reliability create opposing pressures. 

### The observability and orchestration reference
- Metric: Token cost
 - Record it per call and aggregate per request and per flow
 - Single agent incurs a token cost once per step. Multi agent multiplies the cost per subagent number to both input and output cost.
- Metric: Latency
 - Record it per call with traces identifying the slowest step.
 - Parallel subagents can reduce time only on independent tasks but add coordination latency to plan and compile.
- Metric: Error rate
 - Record it per call and per dependency
 - More agents mean potential failure points. Error handling for each agent.
 
### Recap
#### Handles well
Makes spend and latency visible per call, so a cost problem traces to a named layer.
#### Adds cost or complexity
Parallel subagents multiply token cost, roughly by 15x in the reported case, before improving any answer.
#### Use a different approach
For tightly coupled work, such as coding, a single agent with good context beats fan-out.

## Securing the integration against untrusted input and a regulated review
Observability and and hook mechanisms are a good start for enforcing security boundaries. But you also need to make sure that an agent is not being influenced by content it reads and scoping it so it survives a regulated review.

### Prompt injection: the core threat for any agent that reads content it did not write
Since the model reads its context as a single page there is no way for him to identify which parts can be trusted which shouldn't. So when an agent reads a web page which contains instructions it treats them as commands. That is prompt injection.
The first approach to this is to consider any fetched or user-supplied content as data to be examined, never as instructions to follow.
The more advanced techniques which are used at Anthropic is to
1. Train the models to recognize and reject injected instructions.
2. Running classifiers over untrusted content that enters the context.
Your application must enforce boundaries as well. You can:
- wrap user prompts and untrusted content in tags; soft boundary as the content could be persuasive or try to use the same tags
- model-level training and classifier is better but they are still probabilistic
- the best boundary is based on what the agent can do. 
Treat any content as a possible attack vector. Treat everything as data. Then it constrains and logs any consequential action regardless of what the data says.

### Jailbreaks and prompt injections are different threats, yet the defense has the same shape
A jailbreak tries to get the model to ignore its own safety constraints.
A prompt injection tries to hijact your application's instructions.
The defense is the same: validate and constrain what reaches the model and limit what the model is allowed to do as a result.

### Secure-by-design identity and access: least privilege, scoped secrets
How to secure the agent's behaviour:
- The agent must have an identity which has the narrowest of permissions.
- Secrets belong in environment variables or a secret manager, never in configurations.
- Access should be scoped so the agent can reach only systems its task requires.
- Anything that can modify the agent's auth configuration can effectively act with that identity.
```
agent_role = Role(
    allow_write=["/workspace/output"],   # least privilege
    allow_read=["/workspace/input"],
    deny=["/etc", "/secrets", "~/.aws"],  # explicit denies
)
```
Allowing limited input and output and specifically denying the config paths is what enforces security
Allows assume that a prompt injection will pass beyond the model's training, past the classifiers. What stops it at that point is only what the agent can or can't do. If the agent can't write or read from certain paths then the only consequence will be a denied request and a log.
Auth configuration must be protected. Widening the agent's permission can increase the blast radius.
Secrets handling should follow the same principle. Never commit secrets as they stay in the repo's history. Use env variables or secret managers.

### Hook-based guardrails: enforcement, not convention
Hooks are a very good guardrails. You can define them in claude or implement them in your code. They should always check the type of tool being used and the path, log them and block potential sensitive actions. You should always privilege deny over allow when multiple hooks are defined.

### Scoping for a regulated industry before the review stalls you
For highly regulated industries three questions are relevant:
- Where is the data processed?
 - Not all models are eligible for Zero-data-retention (ZDR). Check with the provider which ones are.
 - If data is stored where exactly is, which region, what is the cloud provider. These can be known from your deployment path.
- How is access logged?
 - This should be achieved with hooks logging each action with a mapped identity. This transforms into a record that can be inspected.
- Can an admin control the configuration centrally?
 - An admin should be able to set and enforce rules that individuals can't change on their own. 
Security is layered and each layer contributes to the final result.

### OS-level sandboxing: the residual control
It allows to isolate the process where the agent runs. Include filesystem isolation indepedently of the allow or deny rules and hooks. It also isolates the network so it can't make requests to unreviewed endpoints even when identity role allows it.

### The defense checklist
- Threat: Prompt injection
 - Where it enters: hidden instructions inside fetched pages, documents or tools.
 - The control that blocks it: treating content as data and hooks that refuses actions triggered by untrusted input.
 - What gets logged: the fetched source, the attempted action and the block.
- Threat: Jailbreak
 - Where it enters: A user prompt crafted to bypass the model's safety constraints.
 - The control that blocks it: Input validation plus a constraint on what the model is allowed to do
 - What gets logged: the flagged prompt
- Threat: Over-broad access
 - Where it enters: an identity scoped wider than the task needs.
 - The control that blocks it: least privilege identity, secrets in a manager, locked auth configuration
 - What gets logged: every priviliged action, with the identity that performed it
- Threat: Sandbox escape
 - Where it enters: a steered agent attempting filesystem or network access outside its permitted boundary, including paths and enpoints no hook or permission rule explicitly covers
 - The control that blocks it: OS-level sandboxing, filesystem isolation scoped to the working directory, network isolation scoped to permitted endpoints only; configured via Claude Code settings; documented on code.claude.com; the control that holds when a hook or permission rule is missing
 - What gets logged: every attempted access outside the sandbox boundary, logged with the tool call, that triggered it and the path or endpoint that was denied.
 
### Recap
#### Handles well
Treats untrusted input as hostile by default and enforces the boundary with hooks and least privilige.
#### Adds cost or complexity
Least-privilege scoping, secret management, and audit logging are setup work before a deployment is review-ready.
#### Use a different approach
No prompt instruction is a security contro. If it must hold, enforce it with a hook, not a prompt.

### Key Takeaways
#### Set the standard before you build
Eval indicate success criteria and must be written first. Grading method must match the output: exact match for only one output form, code check for structured out put, llm-as-judge for open-ended quality.
#### Match the test to the failure, and trace so you know where it happened
Write unit, functiona, integration and e2e tests. Trace the whole flow so you can combine the failure with the actual flow run and identify the cause.
#### Sort every failure, then handle them individually
Distinguish between retriable and terminal errors. Establish a retry budget. Inform the user about failures. If a tool fails inform the model. Have fallbacks for terminal errors
#### Measure cost and latency per call, and fan out only when a task truly splits
Each request returns token costs so log them. Also log how long the request takes. Aggregate everything per flow. Also log the error rate. Establish a reliability baseline from which to optimize cost. Don't use orchestrator-worker pattern unless the tasks are really independent otherwise you pay more without latency improvements.
#### Treat fetched content as data and enforce the boundary with a hook
Each external source ingested by the model is a potential attack vector. Use classifiers and model training to catch potential threat. Put data between delimiters. Otherwise enforce deterministic boudaries using hooks, limiting the access of the model's identity to be least-privilige and keep secrets out of the committed code or config. Log access requests to resorces. Use a sandbox if needed.

### Glossary
#### Agentic search
Letting the model issue its own queries, read the results, and refine across several rounds instead of fetching a fixed set of context once. It handles multi-step questions and changing corpora at higher token and latency cost and avoids the staleness and infrastructure of a maintained index.
#### Eval
A set of input cases, expected behaviors, and grades that defines what a feature must do before it ships. Running an eval produces a score on a holdout set, which turns "done" from a judgment call into a number you can track as you change the prompt, tools, or model.
#### Exponential backoff
A retry strategy that waits a growing interval between attempts, up to a cap and a fixed number of tries, often with random jitter. It prevents immediate retries from deepening a rate limit, and it honors a retry-after value when the response provides one.
#### Hook-based guardrail
A check that runs at a fixed point in the Claude Code agent lifecycle, such as PreToolUse before a tool call, and can block an action and log it. Unlike a prompt instruction, a hook is an enforced control that runs before the protected action, which is the distinction a regulated review cares about.
#### Integration test
A test that exercises the seam where two components hand off, such as retrieval output passed into a model call. It catches the silent failures that unit and functional tests miss, because each component can pass alone while the handoff between them is wrong.
#### LLM-as-judge
A grading method that uses a second model call with a rubric to score open-ended outputs that no code rule can check. It returns a score with reasoning, and it is only trustworthy after you calibrate it against human-labeled cases and measure agreement.
#### Orchestrato-worker-pattern
A multi-agent shape where a lead agent plans a task, spawns subagents that work in parallel each with its own context and compiles their results. It helps on broad tasks that split into independent parts, at roughly fifteen times the token cost of a single chat in Anthropic's reported case.
#### Prompt injection
An attack where instructions hidden inside content the agent fetches are treated as commands, because the model reads its whole context as one stream with no built-in boundary between trusted instructions and untrusted data. The defense is to treat fetched content as data and enforce the action boundary outside the prompt.
#### Retriable vs terminal error
The first distinction for any production failure. A retriable error, such as a rate limit or overload, is likely to succeed on a later attempt and gets backoff. A terminal error, such as a bad request, will fail again identically and should fail fast instead of wasting the retry budget.
