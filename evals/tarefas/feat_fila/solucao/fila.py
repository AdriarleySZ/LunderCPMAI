import heapq
import itertools


class Fila:
    def __init__(self):
        self._h = []
        self._n = itertools.count()

    def push(self, item, prioridade=0):
        heapq.heappush(self._h, (prioridade, next(self._n), item))

    def pop(self):
        if not self._h:
            raise IndexError("fila vazia")
        return heapq.heappop(self._h)[2]

    def peek(self):
        if not self._h:
            raise IndexError("fila vazia")
        return self._h[0][2]

    def __len__(self):
        return len(self._h)
