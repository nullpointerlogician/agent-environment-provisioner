# Agent Environment Provisioner — Makefile wrapper
# Convenience targets that delegate to python3 tasks.py

.PHONY: apply destroy test health clean help backup

apply:
	python3 tasks.py apply

destroy:
	python3 tasks.py destroy

destroy-data:
	python3 tasks.py destroy --destroy-data

test:
	python3 tasks.py test

health:
	python3 tasks.py health

clean:
	python3 tasks.py clean

help:
	python3 tasks.py help

backup:
	python3 tasks.py backup
