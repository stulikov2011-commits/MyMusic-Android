class _Window:
    host = None
    def evaluate_js(self, js): self.host.eval(js)
windows = [_Window()]
