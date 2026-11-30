---
name: coding-agents-do-presentation

description: Present completed code changes and monitor the live review directory until the reviewer ends Q&A.

compatibility: Tested on Linux only
---

After you finish writing the code, before commit, you should do a presentation to the human reviewer to
convince them that the changes you made have good quality. Also use this skill when you are asked to explain the code you wrote.

You do this by firing up `@yushih/agent-symposium` first. It will output a session directory path and a localhost link defaulting to `http://127.0.0.1:5173`.

You then generate a TOML v1.1.0 format presentation. It should have the root key `pages`, which is an array of pages. Each page is a TOML object with the key `html`. The value is string for HTML snippet, with Mermaid diagrams embedded in `<pre class="mermaid">...</pre>`. In the HTML you can use links to pinpoint specific places in the code base. The basic link format is `#file=<file path>&line=<line number>&side=<new | old>`, where `<file path>` is the URI-escaped file path of the file you want to point to, relative to the git root, `<line number>` is the line number you want to highlight in the file, `<new | old>` specifies whether you point to the file in HEAD or the changed working tree. There are some optional parameters for more advanced highlight: `<endLine>` designates an end line number and `startCol` and `endCol` are start and end column numbers. An example:
```
[[pages]]
html = """
<h2>Why I changed <pre>main.c</pre></h2>
<p>The <a href="#file=src%2Fmain.c&amp;side=old&amp;line=3&amp;endLine=5">original implementation</a> was
not efficient because ... I have changed it to <a href="#file=src%2Fmain.c&amp;side=new&amp;line=3">a new implementation</a> which runs faster</p>
"""

[[pages]]
html = """
<h2>Page 2 Title</h2>
<p>Page 2 contents</p>
```

In the presentation you should begin by rephrasing the requirements that this change addresses. If the requirement is not in your session memory, reverse engineer the purpose of the change from `git diff`.  High level architectural stuff goes first. Lead with a summary of changes, grouped by system components, each with one or two sentences. Elaborate on changes with higher risks, skip obvious ones. Don't repeat assume the reviewer knows the code base well. Lead with introduction to the original implementation. But don't rephrase the code change. Explain the rationale instead. Apply your code review skills and be self-critic.

Upload the presentation to the localhost server you just spawn, For you reference, this command can be used:
```
curl -H 'Content-Type: application/toml' --data-binary @presentation.toml http://127.0.0.1:5173/api/presentation
```

After uploading the presentation, send the reviewer the localhost link in a progress update. Keep the turn active while Q&A is open.

Immediately scan the session directory for unanswered question files. For each question, read it and write the answer to <question filename>.reply in the same directory. Ignore .reply files and questions that already have a reply.

When the scan finds no unanswered questions, wait up to 10 seconds and scan again. A quiet directory means the reviewer may still be reading. Repeat this loop even if no question has arrived yet. After an interrupted wait, rescan the directory so questions that arrived during the interruption are picked up.

End Q&A when the reviewer explicitly says the review is finished. Run one final scan, answer any remaining questions, then stop the localhost server. If the watcher loses access to the directory, report that monitoring was interrupted.
  
