"""Quem ocupa cada papel de coordenação em uma missão."""

PLANNER = "EXEC-001"
VALIDATOR = "EXEC-002"
# Quem revisa entregas, em ordem de preferência. Ninguém revisa o próprio trabalho.
REVIEWERS = ("EXEC-004", VALIDATOR, PLANNER)
