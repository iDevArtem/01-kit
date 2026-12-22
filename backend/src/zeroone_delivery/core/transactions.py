from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern


async def transaction(db, work):
    async with db.client.start_session() as tx:
        return await tx.with_transaction(
            work,
            read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"),
            max_commit_time_ms=5000,
        )
