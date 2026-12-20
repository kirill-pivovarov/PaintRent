# RecommendationService/server.py
import logging
import random
import grpc
from concurrent import futures

# Импортируем сгенерированные файлы из папки app/generated
from app.generated import rec_service_pb2
from app.generated import rec_service_pb2_grpc

logger = logging.getLogger("RecommendationService")

class RecommendationServicer(rec_service_pb2_grpc.RecommendationServiceServicer):
    
    async def GetRecommendation(self, request, context):
        incoming_ids = list(request.painting_ids)
        count = request.count

        logger.info("Recommendation request received (candidates=%d, requested=%d)", len(incoming_ids), count)

        if len(incoming_ids) <= count:
            selected_ids = incoming_ids
        else:
            selected_ids = random.sample(incoming_ids, count)

        logger.info("Recommendations selected (count=%d)", len(selected_ids))
        return rec_service_pb2.RecommendationResponse(painting_ids=selected_ids)

async def serve(port: int):
    server = grpc.aio.server()
    
    rec_service_pb2_grpc.add_RecommendationServiceServicer_to_server(
        RecommendationServicer(), server
    )
    
    server.add_insecure_port(f"[::]:{port}")
    
    await server.start()
    logger.info("gRPC server listening on port %d", port)
    await server.wait_for_termination()

if __name__ == "__main__":
    import asyncio

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    asyncio.run(serve(8002))
