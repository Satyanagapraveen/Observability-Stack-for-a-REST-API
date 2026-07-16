from fastapi import FastAPI,BackgroundTasks
import asyncio
import httpx
from pydantic import BaseModel
app=FastAPI(title="E-Commerce API")

class OrderRequest(BaseModel):
    product_id:int
    quantity:int

async def save_order_in_db(order_data:dict)->dict:
    await  asyncio.sleep(0.05)
    order_data["status"]="Saved"
    return order_data
async def send_conformation_mail(order_id:str):
    await asyncio.sleep(0.02)
    print(f"Background:sent confirmation mail for {order_id}")
async def process_payment(order:dict)->bool:
    async with httpx.AsyncClient() as client:
        try:
            response=await client.get("http://httpbin.org/delay/0.1")
            return response.status_code==200
        except httpx.RequestError:
            return False
@app.post("/api/v1/orders/")
async def process_request(request:OrderRequest,background_tasks:BackgroundTasks):
     order_data=request.model_dump()
     order_data["id"]="ord_123"
     payment_success=await process_payment(order_data)
     if not payment_success:
         return {"status":"failed","reason":"Payment gateway failed"}
     saved_order=await save_order_in_db(order_data)
     background_tasks.add_task(send_conformation_mail,saved_order["id"])
     return {"status":"success","order":saved_order}






    
