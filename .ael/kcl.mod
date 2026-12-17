[package]
name = "rulepack"
edition = "v0.13.3"
version = "0.1.0"

[dependencies]
ael = { path = ".gen/ael" }
packs = { path = ".gen/packs" }

[ael]
# The documentation site is not part of the package boundaries this trial checks.
ignore = ["website/**"]
