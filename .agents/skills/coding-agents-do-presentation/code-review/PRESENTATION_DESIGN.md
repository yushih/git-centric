This project is a code review tool.
But unlike conventional code review tools, it supports a "presentation" mechanism that works like a presentation software, but working in the code reviewing setting, for the purpose of explaining why the code is changed in a specific way.

Firstly, we define the syntax of the presentation and how it should be played by the Web UI.

The presentation is a TOML v1.1.0 file with the root key `pages`, which is an array of pages.


Each page is a TOML object with the key `html`. The value is string for HTML snippet, with Mermaid diagrams embedded in `<pre class="mermaid">...</pre>`. The HTML can contain links that point to a specific changed line.


The page should be shown on the left side of the screen in a in drawer. The drawer is open by default and can be closed and opened by the user. When it is open, it sequezes the original code review UI assets toward right.

The pages are stacked vertically and all the pages can be scrolled from top to bottom. About each page is a gap showing current page nubmer / total page number.

When rendering the HTML snippets, the UI should render the embedded Mermaid diagrams.

The server should have an endpoint to accept a TOML file. Upon receiving it, the server should pass the file to the Web UI and the Web UI should present it.

curl --fail -H 'Content-Type: application/toml' \
  --data-binary @presentation.toml http://127.0.0.1:5173/api/presentation

