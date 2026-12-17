import os
import struct
from functools import lru_cache
import httpx
from .corpus import DATA, uid, connect, rows


from threading import Lock

_initializing = Lock()


def client():
    with _initializing:
        return _client()


@lru_cache
def _client():
    from pymilvus import MilvusClient

    db = MilvusClient(os.environ["ELECTRO_VECTOR_URI"])
    if db.has_collection("passages"):
        db.load_collection("passages")
    return db


def embed_query(q):
    if os.getenv("BGE_HOME"):
        from .bge import query

        return query(q)
    with httpx.Client(
        transport=httpx.HTTPTransport(uds=os.getenv("MODEL_SOCKET")), timeout=8
    ) as c:
        res = c.post(
            os.getenv("EMBED_URL", "http://localhost/api/embed"),
            json={
                "model": "mxbai-embed-large",
                "input": "Represent this sentence for searching relevant passages: "
                + q,
            },
        )
        return res.raise_for_status().json()["embeddings"][0]


def nearby(q, src):
    result = client().search(
        collection_name="passages",
        data=[embed_query(q)],
        limit=18,
        output_fields=["key", "digest"],
    )
    for r in result[0]:
        e = r["entity"]
        if (
            e["key"] in src
            and e["digest"] == uid(src[e["key"]]["text"])
            and r["distance"] > 0.55
        ):
            yield e["key"]


@lru_cache(maxsize=1)
def neo():
    from neo4j import GraphDatabase

    return GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=("neo4j", os.environ["NEO4J_PASSWORD"]),
        connection_timeout=2,
        max_transaction_retry_time=0,
    )


def graph_edges(keys):
    records = (
        neo()
        .execute_query(
            "UNWIND $keys AS k MATCH (a:ElectroConcept{id:k})-[r:ELECTRO_REL]-(b:ElectroConcept) WHERE r.active AND a.active AND b.active RETURN DISTINCT r.id AS id",
            keys=keys,
            database_="neo4j",
        )
        .records
    )
    return {r["id"] for r in records}


def diagnostics():
    import socket

    def connected(path):
        if not path:
            return False
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(1)
                s.connect(path)
                return True
        except OSError:
            return False

    result = dict(
        status="ok",
        generation=bool(os.getenv("CHAT_MODEL"))
        and (
            connected(os.getenv("CHAT_SOCKET"))
            if os.getenv("CHAT_SOCKET")
            else bool(os.getenv("CHAT_URL"))
        ),
        vector=False,
        neo4j=False,
    )
    if os.getenv("ELECTRO_VECTOR_URI"):
        try:
            db = client()
            result["vector_count"] = int(
                db.get_collection_stats("passages")["row_count"]
            )
            result["vector"] = bool(
                db.search(
                    collection_name="passages", data=[embed_query("三相电路")], limit=1
                )[0]
            )
            result["encoder"] = (
                "BGE-small-zh-v1.5" if os.getenv("BGE_HOME") else "Ollama"
            )
        except Exception as exc:
            result["vector_error"] = type(exc).__name__
    if os.getenv("NEO4J_URI"):
        try:
            result["neo4j"] = neo().get_server_info().agent
        except Exception as exc:
            result["neo4j_error"] = type(exc).__name__
    if not all((result["generation"], result["vector"], result["neo4j"])):
        result["status"] = "degraded"
    return result


def build():
    db = client()
    if not db.has_collection("passages"):
        db.create_collection(
            collection_name="passages", dimension=1024, metric_type="COSINE"
        )
    data = []
    for i, (key, digest, *vector) in enumerate(
        struct.iter_unpack("<48s16s1024b", (DATA / "vectors.bin").read_bytes())
    ):
        data.append(
            dict(
                id=i,
                key=key.rstrip(b"\0").decode(),
                digest=digest.decode(),
                vector=[float(x) for x in vector],
            )
        )
    for i in range(0, len(data), 256):
        db.upsert(collection_name="passages", data=data[i : i + 256])
    db.flush("passages")
    print(db.get_collection_stats("passages"))
    db.close()


def graph_sync():
    from .publication import catalog
    from neo4j import GraphDatabase

    with connect() as run:
        nodes = [n for n in rows(run, "node") if n["active"]]
        edges = [e for e in rows(run, "edge") if e["active"]]
        statements = catalog(run, {s["id"]: s for s in rows(run, "source")},
                             {n["id"]: n for n in nodes})
    with GraphDatabase.driver(
        os.environ["NEO4J_URI"], auth=("neo4j", os.environ["NEO4J_PASSWORD"])
    ) as d:
        d.execute_query(
            "CREATE CONSTRAINT electro_id IF NOT EXISTS FOR (n:ElectroConcept) REQUIRE n.id IS UNIQUE"
        )

        d.execute_query("CREATE CONSTRAINT textbook_id IF NOT EXISTS FOR (n:TextbookKnowledge) REQUIRE n.id IS UNIQUE")

        def sync(tx):
            tx.run("MATCH (k:TextbookKnowledge {owner:'electrolingua'}) DETACH DELETE k")
            tx.run("MATCH (n:ElectroConcept) SET n.active=false")
            tx.run(
                "MATCH (:ElectroConcept)-[r:ELECTRO_REL]->(:ElectroConcept) SET r.active=false"
            )
            tx.run(
                "UNWIND $batch AS n MERGE (v:ElectroConcept{id:n.id}) SET v.active=true,v.name=n.name,v.en=n.en,v.pinyin=n.pinyin,v.kind=n.kind,v.refs=n.refs",
                batch=nodes,
            )
            tx.run(
                "UNWIND $batch AS e MATCH (a:ElectroConcept{id:e.a,active:true}),(b:ElectroConcept{id:e.b,active:true}) MERGE (a)-[r:ELECTRO_REL{id:e.id}]->(b) SET r.active=true,r.rel=e.rel,r.refs=e.refs,r.condition=e.condition",
                batch=edges,
            )
            tx.run("""
                UNWIND $batch AS k
                CREATE (v:TextbookKnowledge {id:k.id,owner:'electrolingua',text:k.text,
                        ref:k.ref,book:k.book,page:k.page,label:k.label})
                WITH v,k UNWIND k.mentions AS id
                MATCH (a:ElectroConcept {id:id})
                CREATE (v)-[:MENTIONS]->(a)
            """, batch=statements)

        with d.session() as session:
            session.execute_write(sync)


if __name__ == "__main__":
    import sys

    if "graph" in sys.argv:
        graph_sync()
    else:
        build()
