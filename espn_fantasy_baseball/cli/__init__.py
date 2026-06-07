"""Command-line interface for ESPN Fantasy Baseball.

The CLI is a thin presentation layer over :mod:`espn_fantasy_baseball.cli.actions`,
which returns plain Python data structures. That separation keeps the action
layer reusable from an MCP server or other front-end.
"""
