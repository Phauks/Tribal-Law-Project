# Readings of the executive orders and proclamations

`2026-12-24-readings.jsonl` holds one line for each of the 740 executive orders, proclamations and presidential memorandums in the project. On December 23 and 24, 2026, AI readers read the whole text of each one and wrote down:

- `nations_concerned`: each nation whose land, people or government the order deals with, in the order's own words, with the nations it is today, how sure the reader is and why.
- `not_linked`: peoples the order names that match no one nation today, or that it names only in passing, with the reason.
- `changes_earlier_orders`: each earlier order this one names and changes, and how.
- `issues`: each place where the record and the order's text differ.

A second reader checked 26 of the orders, chosen at random, and agreed with every nation. That check found one slip in a note and one change of an earlier order that was not written down.

`scripts/law/apply_order_readings.py` puts part of this into the records: the nations matched with high or medium confidence, a note on each earlier order that a later one names, three dates and a few titles. Of the 286 changes the orders name, 77 point to an order this project holds. No person has checked the matches, so the records stay Unverified.
