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


