import pytest

from backend.app.database import Base, make_engine, make_session_factory
from backend.app.models import (
    User,
    Dataset,
    Job,
    PreprocessingRun,
    Image,
)
from backend.app.workers.jobs import (
    _owned,
    _owned_images,
    _begin,
    _fail,
    run_training,
    run_preprocessing,
)


@pytest.fixture
def db_factory():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    try:
        yield factory
    finally:
        engine.dispose()


def create_user(db, email):
    user = User(
        email=email,
        password_hash="test-only-password-hash",
        role="researcher",
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def create_dataset(db, owner_id, name):
    dataset = Dataset(
        owner_id=owner_id,
        name=name,
        source="synthetic",
    )
    db.add(dataset)
    db.flush()
    return dataset


def create_job(db, owner_id, dataset_id, kind, params=None):
    job = Job(
        owner_id=owner_id,
        dataset_id=dataset_id,
        kind=kind,
        status="queued",
        params=params or {},
    )
    db.add(job)
    db.flush()
    return job


def create_image(db, owner_id, dataset_id, filename="image.fits"):
    image = Image(
        owner_id=owner_id,
        dataset_id=dataset_id,
        original_filename=filename,
        storage_key=f"test-{filename.replace('.', '-')}-key",
        sha256=("a" * 64),
        size_bytes=100,
        height=32,
        width=32,
        original_shape=[32, 32],
    )
    db.add(image)
    db.flush()
    return image


def test_owned_rejects_another_users_record(db_factory):
    db = db_factory()

    try:
        user_a = create_user(db, "worker-a@example.test")
        user_b = create_user(db, "worker-b@example.test")

        dataset_b = create_dataset(db, user_b.id, "private-dataset")
        db.commit()

        with pytest.raises(ValueError, match="not owned"):
            _owned(db, Dataset, dataset_b.id, user_a.id, "Dataset")
    finally:
        db.close()


def test_owned_images_accepts_only_correct_owner_and_dataset(db_factory):
    db = db_factory()

    try:
        user_a = create_user(db, "images-a@example.test")
        user_b = create_user(db, "images-b@example.test")

        dataset_a = create_dataset(db, user_a.id, "dataset-a")
        dataset_b = create_dataset(db, user_b.id, "dataset-b")

        image_a = create_image(db, user_a.id, dataset_a.id, "a.fits")
        image_b = create_image(db, user_b.id, dataset_b.id, "b.fits")
        db.commit()

        result = _owned_images(
            db, [image_a.id], user_a.id, dataset_a.id, [image_a.id]
        )
        assert list(result) == [image_a.id]

        with pytest.raises(ValueError, match="missing or not owned"):
            _owned_images(
                db, [image_b.id], user_a.id, dataset_a.id, [image_b.id]
            )
    finally:
        db.close()


def test_owned_images_rejects_duplicate_references(db_factory):
    db = db_factory()

    try:
        user = create_user(db, "duplicates@example.test")
        dataset = create_dataset(db, user.id, "duplicate-test")
        image = create_image(db, user.id, dataset.id)
        db.commit()

        with pytest.raises(ValueError, match="duplicate"):
            _owned_images(
                db, [image.id, image.id], user.id, dataset.id
            )
    finally:
        db.close()


def test_owned_images_rejects_manifest_mismatch(db_factory):
    db = db_factory()

    try:
        user = create_user(db, "manifest@example.test")
        dataset = create_dataset(db, user.id, "manifest-test")
        image = create_image(db, user.id, dataset.id)
        db.commit()

        with pytest.raises(ValueError, match="manifest"):
            _owned_images(
                db, [image.id], user.id, dataset.id, [image.id + 100]
            )
    finally:
        db.close()


def test_training_worker_rejects_foreign_preprocessing_before_storage(
    db_factory,
):
    db = db_factory()

    class StorageMustNotBeAccessed:
        def __init__(self):
            self.path_calls = 0

        def path(self, *args):
            self.path_calls += 1
            raise AssertionError("Storage must not be accessed.")

    storage = StorageMustNotBeAccessed()

    try:
        user_a = create_user(db, "training-a@example.test")
        user_b = create_user(db, "training-b@example.test")

        dataset_a = create_dataset(db, user_a.id, "training-a")
        dataset_b = create_dataset(db, user_b.id, "training-b")

        foreign_parent = create_job(
            db, user_b.id, dataset_b.id, "preprocessing"
        )

        foreign_run = PreprocessingRun(
            owner_id=user_b.id,
            job_id=foreign_parent.id,
            dataset_id=dataset_b.id,
            config={"target_size": 32},
            storage_key="foreign-storage-key",
            n_images=1,
            image_ids=[],
        )
        db.add(foreign_run)
        db.flush()

        training_job = create_job(
            db,
            user_a.id,
            dataset_a.id,
            "training",
            {"preprocessing_run_id": foreign_run.id},
        )

        training_job_id = training_job.id
        db.commit()
    finally:
        db.close()

    run_training(db_factory, storage, training_job_id)

    assert storage.path_calls == 0

    check_db = db_factory()
    try:
        job = check_db.get(Job, training_job_id)
        assert job.status == "failed"
        assert "not owned" in job.error.lower()
    finally:
        check_db.close()


def test_worker_rejects_wrong_job_type(db_factory):
    db = db_factory()

    try:
        user = create_user(db, "wrong-kind@example.test")
        dataset = create_dataset(db, user.id, "wrong-kind-dataset")
        job = create_job(db, user.id, dataset.id, "training")
        job_id = job.id
        db.commit()

        with pytest.raises(ValueError, match="type does not match"):
            _begin(db, job_id, "preprocessing")

        db.refresh(job)
        assert job.status == "queued"
    finally:
        db.close()


def test_worker_does_not_fail_different_job_type(db_factory):
    db = db_factory()

    try:
        user = create_user(db, "fail-kind@example.test")
        dataset = create_dataset(db, user.id, "fail-kind-dataset")
        job = create_job(db, user.id, dataset.id, "training")
        job_id = job.id
        db.commit()

        _fail(
            db,
            job_id,
            ValueError("Unexpected worker error"),
            "preprocessing",
        )

        db.refresh(job)
        assert job.status == "queued"
        assert job.error is None
    finally:
        db.close()


def test_worker_rejects_job_without_owner(db_factory):
    db = db_factory()

    try:
        user = create_user(db, "owner-check@example.test")
        dataset = create_dataset(db, user.id, "owner-check-dataset")
        job = create_job(db, user.id, dataset.id, "training")

        job.owner_id = None
        job_id = job.id
        db.commit()

        with pytest.raises(ValueError, match="no owner"):
            _begin(db, job_id, "training")
    finally:
        db.close()


def test_preprocessing_worker_rejects_foreign_dataset_before_storage(
    db_factory,
):
    db = db_factory()

    class StorageMustNotBeAccessed:
        def __init__(self):
            self.path_calls = 0

        def path(self, *args):
            self.path_calls += 1
            raise AssertionError("Storage must not be accessed.")

    storage = StorageMustNotBeAccessed()

    try:
        user_a = create_user(db, "preprocess-a@example.test")
        user_b = create_user(db, "preprocess-b@example.test")

        dataset_b = create_dataset(db, user_b.id, "foreign-dataset")

        job = create_job(
            db,
            user_a.id,
            dataset_b.id,
            "preprocessing",
        )

        job_id = job.id
        db.commit()
    finally:
        db.close()

    run_preprocessing(db_factory, storage, job_id)

    assert storage.path_calls == 0

    check_db = db_factory()
    try:
        job = check_db.get(Job, job_id)
        assert job.status == "failed"
        assert "not owned" in job.error.lower()
    finally:
        check_db.close()