from fastapi import FastAPI
from routes import message
app=FastAPI(title='message')


@app.get('/')
def hi():
    return {'msg':'message'}


app.include_router(message.router)