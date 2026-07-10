.PHONY: up down build doctor pull-models plan run shell logs clean

COMPOSE = docker compose
OFFICE  = $(COMPOSE) --profile cli run --rm office

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

build:
	$(COMPOSE) build

doctor:
	$(OFFICE) ai-office doctor

pull-models:
	$(COMPOSE) --profile init run --rm model-init

plan:
	$(OFFICE) ai-office plan "$(TASK)"

run:
	$(OFFICE) ai-office run "$(TASK)" --auto-approve

shell:
	$(OFFICE) /bin/bash

logs:
	$(COMPOSE) logs -f ollama browser office

clean:
	$(COMPOSE) down -v
