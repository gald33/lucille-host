# 0007: A browser in the hosted sandbox

Author: lucille-host maintainers. Written 2027-01-01. Status: **draft; built in the pull request that adds
it.** It extends [0006](0006-hosted-mode.md), whose §6 left the browser open. What it says about Lucille's
backend is marked "Lucille policy as of 2027-01-01; not proven by this repository".

## 1. What is asked

A hosted computer should be able to browse, for its user, on demand: open a page, read it, use it. Most
services have no API, and `curl` in `shell.run` sees no page that a script draws.

## 2. The decision

Four operations, **hosted mode only**, under the rules of 0006 §2 (anywhere else they cannot be enabled and a
request is refused `not_enabled`):

- `browser.open {url}`: open an `http` or `https` address, and answer with the page.
- `browser.read {from}`: the open page again, from character `from` of its text.
- `browser.act {page, action, ref, text, approval}`: `click`, `type`, `select`, `enter`, `scroll` or `back`.
- `browser.screenshot {}`: a JPEG of what the window shows, in base64.

They run one program, `/usr/local/bin/lucille-browser`, which is in the image and nowhere else
(`hosted/browser/`). It is not part of the host's package: the host still starts a process only in `_exec.py`,
from an argv the catalog holds, with the request's arguments as one JSON argument after `--`.

**A page is text with numbers.** The program writes the page's visible text in reading order, and each thing
that can be used as `[number:kind "name"]` where it stands. An act names a number and the `page` token of the
answer it came from. The answer to an open or an act
starts at the page's main part, where the page marks one, so a long menu does not fill it. A token is good until the page is read again or goes away, so a number is never used on a
page it was not read from.

**The browser outlives an operation.** The first one starts a server in a session of its own, which holds
Chromium until the container stops; otherwise nothing opened could be read by the next operation. This is the
detached program 0006 §3 already allows for, and the container is what ends it. Only one page is used at a
time: a page that opens another moves the browser to it.

## 3. What needs the user

An act that would **pay, delete, sign up or in, or send** is not done. The answer carries `needs_approval` with
which of these it is (or `confirm`, where the page itself asked "are you sure?"), the site, the element's name,
every filled field of the form, and a one-time `approval`. The same act with that token is done only if the
element, the address and every one of those values are still the same. What counts:

- the words on the element, in English and Hebrew;
- whatever the words, submitting a form that is not a `GET`, or that holds a text area, or an e-mail,
  telephone, file or password field;
- whatever the words, any click or Enter on a page where something was typed that is not a search (choosing
  from a list does not count).

A plain link is followed, unless its words say pay or delete. A link that stays on the page (`href="#"`) is
judged as a button.

**This is recognition, and it can miss.** A button with no word it knows, on a page where nothing was typed,
is clicked. It also stops things that are harmless. It is a second line: nothing is signed in on this browser
unless the user signed in, and the first line is what Lucille asks the user before it starts (Lucille policy
as of 2027-01-01; not proven by this repository).

**The host cannot tell who approved.** It checks that the token is the one it gave and that nothing changed.
That a person tapped is Lucille's to hold (Lucille policy as of 2027-01-01; not proven by this repository).

**Never, with any approval:** typing into a password, card or one-time-code field (`secret_field`); uploading
or downloading a file; granting a page a permission.

## 4. Threat model

| Attack | What stops it | What does not |
|---|---|---|
| A page's text tells Lucille to do something | The act rules above; the text is data, and the operations say so to nobody | What Lucille does with text it reads is Lucille's |
| A page reads or drives the browser's controls | Chromium is driven on a pipe, never a port; the program's own code runs in an isolated world the page's script cannot reach | |
| A page lies about what a button does | The user is shown the site and the values, not only the name | A page can still lie: any page can |
| A page breaks out of Chromium | The container (gVisor, no capabilities, no host mounts: Lucille policy, not proven here) | **Chromium's own sandbox is off.** It needs user namespaces or a setuid helper, and the container gives neither. A page that exploits Chromium can do what `shell.run` can: read this sandbox's files, its sign-ins and its pair's secret among them |
| `shell.run` reads the browser's profile | | Not stopped. Both are the same user, in a computer that is Lucille's to run |
| A page reaches Lucille's or a private network | The sandbox's network rules (Lucille policy, not proven here) | A page served inside the sandbox itself can be opened, on purpose |

## 5. Choices made in building it

- **Chromium from Debian, and the standard library.** The alternative was Playwright, which brings its own
  browser builds and a Node program. What is needed here is a few dozen protocol calls, so a reader can check
  all of it.
- **A window on a virtual display, not headless.** The user will later sign in through a view of that window.
- **No new output form.** The picture is base64 inside the JSON the program prints, small enough to arrive
  whole under the 64 KiB cap. Redaction (0001) still runs on it, as on any text, so `bytes` says how many bytes
  the picture had.

## 6. Not decided yet

The live view through which the user signs in and takes over; frames from another site, which are not read;
files in and out of the browser.
