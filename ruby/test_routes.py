from fastapi import FastAPI
from ruby.app.tasks.router import router as tasks_router

app = FastAPI()
app.include_router(tasks_router)

print('App routes:')
for i, route in enumerate(app.routes):
    print(f'{i}: {type(route).__name__} - {getattr(route, "path", "N/A")} (methods: {getattr(route, "methods", "N/A")})')
    if hasattr(route, 'routes'):
        for sub_route in route.routes:
            print(f'  -> {sub_route.methods} {sub_route.path}')