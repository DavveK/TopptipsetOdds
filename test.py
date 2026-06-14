
### Testar att schemalägga omgångar och skriver ut jobben
from main import BlockingScheduler, schemalägg_omgångar
scheduler = BlockingScheduler(timezone="Europe/Stockholm")
schemalägg_omgångar(scheduler)
for jobb in scheduler.get_jobs():
    print(jobb.id, jobb.trigger)

