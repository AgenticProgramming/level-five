"""The tests this module held were removed by story-290.

They drove the reference tracker script against a stand-in `jq` that wrote
CR LF, as Windows' native jq does, and read the searches the script made for a
carriage return. The script, and the jq output its shell read, were deleted by
story-290: the GitHub adapter runs inside the harness and parses the JSON `gh`
prints itself, so nothing is read through jq and nothing replaced it. A module
cannot be deleted from here, so what remains is this statement.
"""
