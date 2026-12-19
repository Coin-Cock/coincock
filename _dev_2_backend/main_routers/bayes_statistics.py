"""Order-center Bayesian statistics endpoints."""

from fastapi import APIRouter

from main_app.schemas import BayesModelLayoutRequest, BayesModelRequest
from main_modules import module_bayes_statistics


router = APIRouter()


@router.get("/bayes-statistics")
def get_bayes_statistics_api(page: int = 1, page_size: int = 50):
    return module_bayes_statistics.build_page_response(page, page_size)


@router.get("/bayes-statistics/samples/{sample_id}/position")
def locate_bayes_sample_position_api(sample_id: str, page_size: int = 50):
    return module_bayes_statistics.locate_sample_position(sample_id, page_size)


@router.post("/bayes-statistics/models")
def create_bayes_model_api(payload: BayesModelRequest):
    return module_bayes_statistics.create_model(payload.model_dump(exclude_unset=True))


@router.patch("/bayes-statistics/models/{model_id}")
def update_bayes_model_api(model_id: str, payload: BayesModelRequest):
    return module_bayes_statistics.update_model(model_id, payload.model_dump(exclude_unset=True))


@router.delete("/bayes-statistics/models/{model_id}")
def delete_bayes_model_api(model_id: str):
    return module_bayes_statistics.delete_model(model_id)


@router.put("/bayes-statistics/models/layout")
def update_bayes_model_layout_api(payload: BayesModelLayoutRequest):
    return module_bayes_statistics.update_model_layout(payload.model_order)


@router.post("/bayes-statistics/models/{model_id}/samples/{sample_id}")
def add_bayes_model_sample_api(model_id: str, sample_id: str):
    return module_bayes_statistics.add_model_sample(model_id, sample_id)


@router.delete("/bayes-statistics/models/{model_id}/samples/{sample_id}")
def remove_bayes_model_sample_api(model_id: str, sample_id: str):
    return module_bayes_statistics.remove_model_sample(model_id, sample_id)
