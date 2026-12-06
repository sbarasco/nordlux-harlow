"""Provisioning + configuration en un seul enchaînement (fenêtre proxy ~60 s)."""
import asyncio, sys
from bleak import BleakScanner
import provision
from mesh import Mesh
from configure import configure

async def find_and_provision():
    for attempt in range(5):
        found = asyncio.Event(); holder = {}
        def cb(d, adv):
            if provision.PROV_SVC in adv.service_uuids:
                holder["d"] = d; found.set()
        try:
            async with BleakScanner(cb):
                await asyncio.wait_for(found.wait(), 15)
                await asyncio.sleep(0.5)
                return await provision.provision(holder["d"])
        except Exception as e:
            print("tentative", attempt + 1, "échouée:", repr(e)[:100])
    sys.exit("échec du provisioning (reset nécessaire ?)")

async def main():
    await find_and_provision()
    async with Mesh() as m:
        await configure(m)
    print("lampe configurée")

def run():
    asyncio.run(main())

if __name__ == "__main__":
    run()
