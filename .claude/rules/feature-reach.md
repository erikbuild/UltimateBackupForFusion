# feature reach

a feature is a capability on a **domain concept**, not a widget on one screen. the request
names one surface because that is where the person was standing when they needed it. the
feature is not finished until it reaches every surface that concept already has.

this failure is easy to miss because the delivered thing works. "add notes to the customer
page" ships and passes review; then a colleague opens the same customer from a conversation,
an order, or a search result, and the notes are not there. so the feature exists and nobody
uses it - and the surfaces without it now lie by omission, because a customer with notes and
a customer whose notes are simply not rendered here look identical.

## the method

1. **name the concept, not the screen.** "notes on a CUSTOMER", never "notes on the customer
   page". if it cannot be named in one noun, the feature is not scoped yet
2. **inventory where that concept already appears.** grep the concept, its id, its route and
   its type name. list every page, panel, list row, search result, export, api payload,
   notification and background job that already touches it. this list is the real size of the
   feature, and it is usually several times the size of the request
3. **decide every entry out loud.** for each surface: does this capability belong here? three
   legal answers - **now**, **owed** (with the reason and a tracker entry), or **no** (with the
   reason). "did not think about it" is the only illegal answer, and it is the one that
   actually happens
4. **check the cross-cutting obligations.** a new capability almost always owes these even
   though nobody asks for them:

| obligation | the question |
|---|---|
| read surfaces | everywhere the concept is displayed, is the new fact displayed, or deliberately absent |
| write surfaces | can it be created from where the user notices it is missing, or only from the one screen it was built on |
| search + filter | is it findable by its content, and can a list be filtered or sorted by it |
| permissions | who may read and write it, at which bar, on **every** path that serves it - not just the new one |
| audit | is a write recorded, with who and when |
| personal data | retention, export (art 15/20) and erasure (art 17), if it holds anything about a person |
| realtime | does a colleague looking at the same object see it appear, or only after a reload |
| export + api | does it ride in the payloads and the machine-readable lanes, or silently not |
| i18n | does its copy exist in every shipped language |

5. **state the reach when reporting.** name the surfaces covered and the ones deliberately
   left, so the next person extends it instead of rediscovering the gap as a bug

## the two tests

- **could a user find it from where they already are?** if they must remember the feature
  exists and navigate to one particular screen, it is not integrated - it is a page that
  happens to contain it
- **two colleagues opening the same object by two different routes must see the same facts.**
  a capability that depends on which door you came through is a defect that presents as a
  missing feature, and it is reported as "your app lost my note"

## reach is not scope creep

widening a feature past what was asked is not the same as reaching its surfaces:

- **reach** - the same capability, on the same concept, wherever that concept already lives.
  owed, and part of the estimate
- **creep** - new capabilities, new concepts, new decisions nobody asked for. refused

a note that must be readable from the conversation, the order and the search hit is reach. a
note that grows categories, mentions and an approval workflow is creep. when the two are hard
to separate, ask whether you are adding **surfaces** or adding **behaviour**.

reach that cannot be finished in this change is not dropped, it is **named**: the tracker entry
with the surface and the reason is what stops a half-reaching feature from being mistaken for a
finished one.
