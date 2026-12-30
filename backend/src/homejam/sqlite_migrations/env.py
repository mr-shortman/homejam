"""The migrations of the databases from before PostgreSQL. There will be no new ones: `library_file.py` brings
such a file to the last of these versions and takes it over from there."""

from alembic import context

# On purpose not in one transaction: some of them switch the foreign keys off.
with context.config.attributes["engine"].connect() as connection:
    context.configure(connection=connection, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
    connection.commit()
