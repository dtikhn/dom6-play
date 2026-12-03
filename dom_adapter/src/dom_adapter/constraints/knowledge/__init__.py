"""Facts about the game that the rules and the writer need, each with evidence and provenance.

Resolution order for anything nation-specific: a measured value (`data/measured`,
recorded by an oracle experiment) beats a decoded nation attribute, which beats
a CSV column, which beats the manual's default. `staticdata` stays the raw
table access; this package answers "what will the host charge or allow".
"""
