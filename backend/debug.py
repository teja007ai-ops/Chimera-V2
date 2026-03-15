import traceback
import sys

def main():
    try:
        import main as backend_main
        gen = backend_main.lifespan(None)
        import asyncio
        async def run():
            async with gen:
                pass
        asyncio.run(run())
    except Exception as e:
        with open("real_crash.txt", "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())

if __name__ == "__main__":
    main()
