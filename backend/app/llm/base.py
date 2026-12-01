from typing import Protocol

from app.schemas import InvoiceFields


class Extractor(Protocol):
    name: str

    def extract(self, text: str) -> InvoiceFields: ...
