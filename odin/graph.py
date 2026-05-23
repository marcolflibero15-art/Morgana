class MemoryGraph:

    def __init__(self):
        self.edges = {}

    def link(self, a, b):

        self.edges.setdefault(a, set()).add(b)
        self.edges.setdefault(b, set()).add(a)

    def get_links(self, node_id):

        return list(self.edges.get(node_id, []))

    def strengthen(self, a, b):

        # rinforzo implicito (più peso = più connessione)
        self.link(a, b)