# Capturing a library or API

A library has no interface. Its users read code and look at what it returns, so
that is what the demo shows: code appearing on one side, real output on the
other.

Use `"strategy": "code"`. Mechanically this is the same surface as the terminal
strategy — `surface.py` runs real code and embeds real output — but laid out as
two panes and paced differently.

## The shape that works

```jsonc
{
  "id": "03-usage",
  "narration": "Three lines to parse it, and you get back typed objects, not dicts.",
  "surface": {
    "panes": ["example.py", "output"],
    "steps": [
      { "pane": 0, "type": "from tinyparse import parse\n\ndoc = parse(open('order.xml'))\nprint(doc.items[0].sku)",
        "cps": 34, "prompt": "" },
      { "pane": 1, "run": "python examples/order.py", "prompt": "", "type": "" }
    ]
  },
  "actions": [
    { "do": "goto", "url": "file://<workspace>/surface/index.html?beat=03-usage" },
    { "do": "waitFor", "selector": "body[data-state=done]" },
    { "do": "hold", "ms": 1600 }
  ]
}
```

Set `"prompt": ""` so the code pane has no shell prompt in front of it. Keep the
executed file in the repo (`examples/`) rather than pasting a heredoc — then the
code on screen is code that is version-controlled and actually runs, and the
demo cannot drift from the library.

## Choosing the code

The instinct is to show the API surface. Resist it — a demo is not documentation.

- **Show the shortest path to the thing that is hard elsewhere.** If the library
  exists because the alternative is forty lines of boilerplate, show the three
  lines and let the narration name the forty.
- **Real values, not `foo`/`bar`.** Placeholder identifiers make a library look
  like a toy. Use a plausible domain object.
- **Show the return value, not just the call.** The output pane is the payoff.
  Typed objects, a parsed structure, a benchmark number — whatever the claim is.
- **Six to ten lines per beat.** More than that is unreadable at 1080p and
  nobody pauses a demo to read code.

## For an HTTP API with no UI

Two good options:

**Request and response side by side.** Left pane the `curl`, right pane the JSON.
Real request, real response, and it reads instantly to anyone technical.

```jsonc
{ "pane": 0, "run": "curl -s localhost:8000/v1/orders/42 | jq .", "cps": 30 }
```

**A generated docs page**, if the project produces one (OpenAPI, Swagger UI,
Redoc). That is a real web surface, so switch to the `web` strategy and film it
like any other app — and it has the advantage of being something the project
genuinely ships.

## Benchmarks and claims

If the project's argument is performance, the demo should show the measurement
running, not a screenshot of a number. Run the real benchmark in a beat and let
the output appear. A number that appears while you watch is credible in a way a
number on a slide is not.

Keep the comparison honest: show the command, show the machine if it matters,
and do not crop out the caveats. A technical audience checks.

## Syntax highlighting

The surface renders plain monospace text with a colour for output. That is
deliberate — a half-correct highlighter is more distracting than none, and every
language would need its own.

If highlighting genuinely matters for the project, generate a highlighted HTML
fragment with a tool the repo already uses (many docs sites ship one) and set it
as the pane's `output` with `--dry-run`. Do this only if the project's own
documentation is built around highlighted samples; otherwise the plain rendering
reads as clean rather than as lacking.
