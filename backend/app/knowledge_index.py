from pathlib import Path
from threading import Lock
from uuid import UUID

import httpx
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

DIMENSION = 384


class KnowledgeError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


class MiniLM:
    def __init__(self, directory: Path):
        self.directory = directory
        self.lock = Lock()
        self.session = None
        self.tokenizer = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with self.lock:
            if self.session is None:
                graph = self.directory / "model.onnx"
                tokenizer = self.directory / "tokenizer.json"
                if not graph.is_file() or not tokenizer.is_file():
                    raise KnowledgeError("Set up the local MiniLM embedding model.", 503)
                config = ort.SessionOptions()
                config.intra_op_num_threads = 4
                config.inter_op_num_threads = 1
                try:
                    encoder = Tokenizer.from_file(str(tokenizer))
                    encoder.enable_truncation(max_length=256)
                    encoder.enable_padding()
                    session = ort.InferenceSession(
                        str(graph), config, providers=["CPUExecutionProvider"]
                    )
                except (OSError, RuntimeError, ValueError) as exc:
                    raise KnowledgeError(
                        "The local embedding model could not be loaded.", 503
                    ) from exc
                self.session, self.tokenizer = session, encoder
            embeddings = []
            for start in range(0, len(texts), 24):
                encoded = self.tokenizer.encode_batch(texts[start : start + 24])
                inputs = {
                    "input_ids": np.asarray([item.ids for item in encoded], dtype=np.int64),
                    "attention_mask": np.asarray(
                        [item.attention_mask for item in encoded], dtype=np.int64
                    ),
                    "token_type_ids": np.asarray(
                        [item.type_ids for item in encoded], dtype=np.int64
                    ),
                }
                hidden = self.session.run(None, inputs)[0]
                mask = inputs["attention_mask"][..., None]
                mean = (hidden * mask).sum(axis=1) / mask.sum(axis=1).clip(min=1)
                embeddings.extend(
                    (mean / np.linalg.norm(mean, axis=1, keepdims=True).clip(min=1e-12)).tolist()
                )
            return embeddings


def condition(key: str, value: str) -> dict:
    return {"key": key, "match": {"value": value}}


class VectorIndex:
    def __init__(self, url: str, collection: str):
        self.url = url
        self.collection = collection
        self.path = f"/collections/{collection}"

    def call(self, method: str, path: str, payload: dict | None = None, *, missing: bool = False):
        try:
            with httpx.Client(base_url=self.url, timeout=5, trust_env=False) as client:
                response = client.request(method, self.path + path, json=payload)
                if response.status_code == 404 and missing:
                    return None
                if method == "PUT" and not path and response.status_code == 409:
                    return self.call("GET", "")
                response.raise_for_status()
                return response.json()["result"]
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise KnowledgeError("The local Qdrant index is unavailable.", 503) from exc

    def ensure(self):
        if self.call("GET", "", missing=True) is None:
            try:
                self.call("PUT", "", {"vectors": {"size": DIMENSION, "distance": "Cosine"}})
            except KnowledgeError:
                # Another worker may have created the same collection after our first read.
                if self.call("GET", "", missing=True) is None:
                    raise

    def remove(self, workspace: UUID, document: UUID):
        self.call(
            "POST",
            "/points/delete?wait=true",
            {
                "filter": {
                    "must": [
                        condition("workspace", str(workspace)),
                        condition("document", str(document)),
                    ]
                },
            },
            missing=True,
        )

    def replace(self, workspace: UUID, document: UUID, points: list[dict]):
        self.ensure()
        self.remove(workspace, document)
        for start in range(0, len(points), 64):
            self.call("PUT", "/points?wait=true", {"points": points[start : start + 64]})

    def query(self, workspace: UUID, owner: UUID, vector: list[float]) -> list[tuple[UUID, float]]:
        result = self.call(
            "POST",
            "/points/query",
            {
                "query": vector,
                "limit": 48,
                "score_threshold": 0.24,
                "with_payload": False,
                "filter": {
                    "must": [condition("workspace", str(workspace))],
                    "should": [
                        condition("visibility", "workspace"),
                        condition("owner", str(owner)),
                    ],
                },
            },
            missing=True,
        )
        if result is None:
            return []
        try:
            return [(UUID(point["id"]), float(point["score"])) for point in result["points"]]
        except (ValueError, KeyError, TypeError) as exc:
            raise KnowledgeError("The local Qdrant index returned an invalid result.", 503) from exc
