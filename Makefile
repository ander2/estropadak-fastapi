DIST_DIR := dist
VERSION ?= $(shell sed -n '/^version = "/{s/^version = "\([^"]*\)".*/\1/p;q;}' pyproject.toml)
DOCKER_IMAGE := estropadak-fastapi:$(VERSION)
ARTIFACT := $(DIST_DIR)/estropadak-fastapi-$(VERSION).tar.gz
DESTINATION := estropadak:~/libs/

# Everything the Dockerfile copies into the image.
SOURCES := Dockerfile pyproject.toml uv.lock log_conf.yaml $(shell find app -type f -name '*.py')

all: dockerbuild publish

dockerbuild: $(ARTIFACT)

$(ARTIFACT): $(SOURCES)
	@mkdir -p $(DIST_DIR)
	@echo "Building $(DOCKER_IMAGE)"
	docker build -t $(DOCKER_IMAGE) .
	@echo "Creating $@"
	docker save $(DOCKER_IMAGE) | gzip > $@

publish: $(ARTIFACT)
	@echo "Copying $< to $(DESTINATION)"
	scp $< $(DESTINATION)

clean:
	rm -f $(ARTIFACT)

.PHONY: all dockerbuild publish clean
