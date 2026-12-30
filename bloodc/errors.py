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
