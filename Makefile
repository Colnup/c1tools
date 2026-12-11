SHELL := /usr/bin/fish


install:
	-uv tool uninstall c1tools
	uv tool install --editable .
	c1 --install-completion
	c1 --show-completion fish | source
	echo "c1 --show-completion fish | source" | wl-copy