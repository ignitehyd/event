from app import create_app

app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("index:app", host="0.0.0.0", port=8001, reload=True, timeout_keep_alive=75)
