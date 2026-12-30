class BloodError(Exception):
    def __init__(self, message, line=None, col=None, filename=None):
        self.message = message
        self.line = line
        self.col = col
        self.filename = filename
        location = ""
        if filename:
            location += f"{filename}:"
        if line is not None:
            location += f"{line}:"
            if col is not None:
                location += f"{col}:"
            location += " "
        super().__init__(f"{location}error: {message}")

    def format_with_source(self, source):
        text = str(self)
        if source is None or self.line is None:
            return text
        lines = source.splitlines()
        if not (1 <= self.line <= len(lines)):
            return text
        snippet = lines[self.line - 1]
        caret = " " * (max(self.col or 1, 1) - 1) + "^"
        return f"{text}\n    {snippet}\n    {caret}"
