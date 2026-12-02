from copy import deepcopy


class FakeCursor:
    def __init__(self, documents):
        self.documents = list(documents)
        self.offset = 0
        self.maximum = len(self.documents)

    def sort(self, key, direction):
        self.documents.sort(
            key=lambda document: document.get(key),
            reverse=direction < 0,
        )
        return self

    def skip(self, count):
        self.offset = count
        return self

    def limit(self, count):
        self.maximum = count
        return self

    def __iter__(self):
        return iter(
            deepcopy(self.documents[self.offset:self.offset + self.maximum])
        )


class FakeCollection:
    def __init__(self, documents=None):
        self.documents = deepcopy(documents or [])

    @staticmethod
    def _matches(document, query):
        for key, expected in query.items():
            actual = document.get(key)
            if isinstance(expected, dict) and "$ne" in expected:
                if actual == expected["$ne"]:
                    return False
            elif actual != expected:
                return False
        return True

    def find(self, query=None):
        query = query or {}
        return FakeCursor(
            document
            for document in self.documents
            if self._matches(document, query)
        )

    def find_one(self, query):
        document = next(
            (
                document
                for document in self.documents
                if self._matches(document, query)
            ),
            None,
        )
        return deepcopy(document) if document else None

    def count_documents(self, query):
        return sum(
            self._matches(document, query)
            for document in self.documents
        )

    def insert_one(self, document):
        self.documents.append(deepcopy(document))

    def update_one(self, query, update):
        document = next(
            (
                document
                for document in self.documents
                if self._matches(document, query)
            ),
            None,
        )
        if document is None:
            return type(
                "UpdateResult",
                (),
                {"matched_count": 0, "modified_count": 0},
            )()

        updates = update.get("$set", {})
        modified = any(document.get(key) != value for key, value in updates.items())
        document.update(deepcopy(updates))
        return type(
            "UpdateResult",
            (),
            {"matched_count": 1, "modified_count": int(modified)},
        )()

    def delete_one(self, query):
        document = next(
            (
                document
                for document in self.documents
                if self._matches(document, query)
            ),
            None,
        )
        if document is None:
            return type("DeleteResult", (), {"deleted_count": 0})()
        self.documents.remove(document)
        return type("DeleteResult", (), {"deleted_count": 1})()
