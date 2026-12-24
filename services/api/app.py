"""ASE Web API"""

import json
import os
import uuid
from urllib.parse import quote

from fastapi import FastAPI, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from ase_studio import backend

from models import User, Project, Job
import dao
from sqlalchemy.orm import Session

import storage

from schemas import CreateProject, RenameProject, DeleteProject, DuplicateProject, SaveProject, SaveConfig, RunJob, JobCreated, JobStatus, CreateSubmission

from auth import current_user, logout_data

from helper import name_prefix


DOWNLOAD_CSV_URL_BASE = "./api/pipeline/csv/download?name="

app = FastAPI(title="ASE Web API")

# --- MISCELLANEOUS STUFF ---

@app.get("/api/health")
def get_health():
    """ Returns a dictionary with the used versions """
    return {"ok": True, "apiVersion": backend.STUDIO_API_VERSION,
            "version": backend.STUDIO_VERSION,
            "o3Defaults": backend.DEFAULT_O3_CONFIG,
            "features": {
                "developerMode": backend.DEVELOPER_MODE,
                "memoryConfiguration": backend.ENABLE_MEMORY_CONFIGURATION,
                "multiIssueCpu": backend.ENABLE_MULTI_ISSUE_CPU,
            }
        }
    
@app.get("/api/logout")
def logout(request: Request):
    """ Logs the user out """
    logout_url, cookie_names = logout_data(request)

    # build the response with the redirect to Keycloak logout
    response = RedirectResponse(logout_url)
    # set the cookies to expire in the redirect response
    for name in cookie_names:
        response.delete_cookie(name)
    
    # tell the browser to throw away the copy in cache otherwise it may reuse the old cookies and log in again
    response.headers["Clear-Site-Data"] = '"cache"'
    
    return response

# --- PROJECTS STUFF ---

@app.get("/api/projects")
def get_projects(owner: uuid.UUID = Depends(current_user)):
    """ Retieves user's projects """
    
    with Session(dao.engine) as session, session.begin():
        projects = dao.list_project_names(session, owner)
    
    return {"projects": projects}

@app.post("/api/projects")
def create_project(body: CreateProject, owner: uuid.UUID = Depends(current_user)):
    """ Creates a new project """
    
    name = backend.validate_project_name(body.name)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.create_project(session, owner, name)
        storage.write_source(project, backend.TEMPLATE)
    
    return {"ok": True, "name": name}

@app.patch("/api/projects")
def rename_project(body: RenameProject, owner: uuid.UUID = Depends(current_user)):
    """ Renames a project """
    
    oldName = backend.validate_project_name(body.name)
    newName = backend.validate_project_name(body.newName)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, oldName)
        if project is None:
            backend.fail("This project does not exist.")
        dao.rename_project(session, project, newName)
    
    return {"ok": True, "name": newName}

@app.delete("/api/projects")
def delete_project(body: DeleteProject, owner: uuid.UUID = Depends(current_user)):
    """Delete a project and all its files"""
    if body.confirmation != body.name:
        backend.fail("Project deletion was not confirmed.")
    name = backend.validate_project_name(body.name)

    # expire_on_commit=False: project.owner and project.id are accessible after commit
    with Session(dao.engine, expire_on_commit=False) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("Project not found.", 404)
        dao.delete_project(session, project)

    # After the commit so even if s3 fails, the project is still deleted from the database
    storage.delete_project(project)
    return {"ok": True}

@app.post("/api/projects/duplicate")
def duplicate_project(body: DuplicateProject, owner: uuid.UUID = Depends(current_user)):
    """Duplicate a project without its last run"""
    new_name = backend.validate_project_name(body.newName)

    with Session(dao.engine) as session, session.begin():
        source = dao.get_project(session, owner, body.name)
        if source is None:
            backend.fail("Project not found.", 404)
        copy = dao.create_project(session, owner, new_name)
        storage.copy_project_files(source, copy)

    return {"ok": True, "name": new_name}

@app.get("/api/project")
def get_project(name: str, owner: uuid.UUID = Depends(current_user)):
    """ Retieves a project """
    name = backend.validate_project_name(name)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("This project does not exist.")
        source = storage.read_source(project)
        config = storage.read_config(project)
    
    source = backend.clean_source(source)

    return {"name": name,
            "sourceName": storage.SOURCE_FILE,
            "text": source,
            "protectedLines": backend.protected_lines(source),
            "isa": backend.riscv_isa_for_config(config),
            "config": config,
            }

@app.post("/api/save")
def save_project(body: SaveProject, owner: uuid.UUID = Depends(current_user)):
    """ Saves a project """
    name = backend.validate_project_name(body.name)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("This project does not exist.")
        storage.save_source(project, body.text, body.allowScaffoldEdit)
    
    return {"ok": True}
    

@app.post("/api/config")
def save_config(body: SaveConfig, owner: uuid.UUID = Depends(current_user)):
    """ Saves a project configuration """
    
    name = backend.validate_project_name(body.name)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("This project does not exist.")
        config = backend.validate_config(body.config)
        storage.save_config(project, config)
        
    return config

@app.get("/api/config")
def get_config(name: str, owner: uuid.UUID = Depends(current_user)):
    """ Retieves a project configuration """
    
    name = backend.validate_project_name(name)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("This project does not exist.")
        config = storage.read_config(project)
        
    return config

@app.get("/api/pipeline")
def get_pipeline(name: str, owner: uuid.UUID = Depends(current_user)):
    """ Retieves the last known pipeline for a project """
    
    name = backend.validate_project_name(name)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("Project not found.", 404)
        last_run = storage.read_last_run(project)

    if last_run is None:
        backend.fail("No trace has been generated for this project.", 404)

    return last_run["pipeline"]

@app.get("/api/symbols")
def get_symbols(name: str, owner: uuid.UUID = Depends(current_user)):
    """ Retieves the last known symbols for a project """
    
    name = backend.validate_project_name(name)
    
    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("Project not found.", 404)
        last_run = storage.read_last_run(project)
    
    if last_run is None:
        return {"symbols": [], "initialMemory": {}, "memoryMap": []}
    
    symbols = last_run["pipeline"]["dataSymbols"]
    initialMemory = last_run["pipeline"]["initialMemory"]
    memoryMap = last_run["pipeline"]["memoryMap"]
    
    return {"symbols": symbols, "initialMemory": initialMemory, "memoryMap": memoryMap}
        

# --- JOBS STUFF ---

@app.post("/api/run")
def run_job(body: RunJob, owner: uuid.UUID = Depends(current_user)):
    """Queue a simulation of a project"""
    name = backend.validate_project_name(body.name)
    job_id = uuid.uuid4()
    request_key = storage.job_key(job_id, storage.REQUEST_FILE)

    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("Project not found.", 404)
        
        dao.create_job(session, job_id, owner, "run", request_key, project.id)
        storage.save_source(project, body.text, body.allowScaffoldEdit)

        # What the worker needs to run the original backend
        request = {
            "name": name,
            "text": body.text,
            "config": storage.read_config(project),
            "allowScaffoldEdit": body.allowScaffoldEdit,
        }
        storage.write_request(job_id, request)

    return {"jobId": job_id}

@app.get("/api/jobs/active")
def get_active_job(owner: uuid.UUID = Depends(current_user)):
    """Return the user's pending or running job so the page can wait for it again after a reload"""
    
    with Session(dao.engine) as session, session.begin():
        dao.fail_stale_jobs(session, owner)   # a job whose worker died is not active
        job = dao.get_active_job(session, owner)
        active = None
        
        if job is not None:
            project_name = None
            if job.project is not None:   # submissions have no project
                project = dao.get_project_by_id(session, job.project)
                project_name = project.name
            active = {"id": job.id, "kind": job.kind, "project": project_name}

    return {"job": active}

@app.get("/api/jobs/{job_id}")
def get_job(job_id: uuid.UUID, owner: uuid.UUID = Depends(current_user)):
    """Return the state of a job and, when it is done, its result"""
    
    with Session(dao.engine) as session, session.begin():
        dao.fail_stale_jobs(session, owner)   # a job whose worker died must not be awaited forever
        job = dao.get_job(session, owner, job_id)
        if job is None:
            backend.fail("Job not found.", 404)
        
        status = job.status
        result = None
        
        if status == "done":
            result = storage.read_result(job)
            if result is None:
                backend.fail("The result of this job is no longer available.", 404)
            
            # The first time a successful run is read it becomes the project's last run
            if job.kind == "run" and result.get("ok") and dao.claim_result(session, job):
                project = dao.get_project_by_id(session, job.project)
                if project is not None:
                    storage.write_last_run(project, result)

    return {"id": job_id, "status": status, "result": result}

@app.get("/api/pipeline/csv")
def get_pipeline_csv(name: str, owner: uuid.UUID = Depends(current_user)):
    """Return link that downloads the full pipeline CSV of the project's last run"""
    
    name = backend.validate_project_name(name)

    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("Project not found.", 404)

        last_run = storage.read_last_run(project)
        if last_run is None:
            backend.fail("No trace has been generated for this project.", 404)

        # check if the existing csv is from an old job or this one's
        if not last_run["pipeline"].get("tooLarge"):
            backend.fail("The full pipeline CSV is not available for this project.", 404)

    url = DOWNLOAD_CSV_URL_BASE + quote(name)

    return {"url": url}

@app.get("/api/pipeline/csv/download")
def download_pipeline_csv(name: str, owner: uuid.UUID = Depends(current_user)):
    """Actually downloads the full pipeline CSV of the project's last run"""
    
    name = backend.validate_project_name(name)

    with Session(dao.engine) as session, session.begin():
        project = dao.get_project(session, owner, name)
        if project is None:
            backend.fail("Project not found.", 404)

        last_run = storage.read_last_run(project)
        if last_run is None:
            backend.fail("No trace has been generated for this project.", 404)

        # check if the existing csv is from an old job or this one's
        if not last_run["pipeline"].get("tooLarge"):
            backend.fail("The full pipeline CSV is not available for this project.", 404)

        project_csv_key = storage.project_key(project, storage.LAST_RUN_CSV_FILE)
        
    stream = storage.open_stream(project_csv_key)
    
    if stream is None:
        backend.fail("The full pipeline CSV is not available for this project.", 404)
        
    return StreamingResponse(
        stream,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})

# --- SUBMISSIONS STUFF ---

@app.post("/api/submit")
def create_submission(body: CreateSubmission, owner: uuid.UUID = Depends(current_user)):
    """Queue a submission of the selected projects"""

    # --- SUBMISSION VALIDATION ---

    # The checks of the original create_submission, done here before creating the job:
    # a mistake is answered at once, without waiting in the queue
    if not backend.ASSIGNMENT_NAME.fullmatch(body.assignment):
        backend.fail("Assignment names may contain letters, digits, '_' and '-'.")
    if len(body.projects) == 0:
        backend.fail("Select at least one project for the submission.")
    if len(body.projects) > backend.MAX_SUBMISSION_PROJECTS:
        backend.fail(f"Select no more than {backend.MAX_SUBMISSION_PROJECTS} projects.")

    # --- PREPARATION ---

    names = []
    for entry in body.projects:
        name = backend.validate_project_name(entry.name)
        if name in names:
            backend.fail(f"The project '{name}' was selected more than once.")
        names.append(name)

    backend.decode_submission_attachments(body.attachments)


    # --- PUTTING JOB IN QUEUE ---


    job_id = uuid.uuid4()
    request_key = storage.job_key(job_id, storage.REQUEST_FILE)

    with Session(dao.engine) as session, session.begin():
        # Like /api/run: the job first, so a second job of the same user is refused before saving anything
        dao.create_job(session, job_id, owner, "submission", request_key, project_count=len(body.projects))

        # The projects as they are saved on S3. The one open in the editor has its source:
        # it is saved first, like the original create_submission does
        projects = []
        for entry in body.projects:
            name = backend.validate_project_name(entry.name)
            project = dao.get_project(session, owner, name)
            if project is None:
                backend.fail("Project not found.", 404)
            if entry.source is not None:
                storage.save_source(project, entry.source, entry.allowScaffoldEdit)
            projects.append({"name": name,
                             "text": storage.read_source(project),
                             "config": storage.read_config(project)})
    
        # What the worker needs to run the original create_submission
        user = dao.get_user(session, owner)
        request = {
            "assignment": body.assignment,
            "expandLoops": body.expandLoops,
            "namePrefix": name_prefix(user),
            "projects": projects,
            "attachments": body.attachments,
        }
        storage.write_request(job_id, request)

    return {"jobId": job_id}

@app.get("/api/jobs/{job_id}/archive")
def get_job_archive(job_id: uuid.UUID, owner: uuid.UUID = Depends(current_user)):
    """Return a link that downloads the ZIP of a finished submission"""

    with Session(dao.engine) as session, session.begin():
        job = dao.get_job(session, owner, job_id)
        if job is None:
            backend.fail("Job not found.", 404)
        if job.kind != "submission" or job.status != "done":
            backend.fail("The submission ZIP is not available.", 404)
        result = storage.read_result(job)

    # A failed submission (build error, timeout...) has no ZIP
    if result is None or "archive" not in result:
        backend.fail("The submission ZIP is not available.", 404)

    url = f"./api/jobs/{job_id}/archive/download"
    return {"url": url}

@app.get("/api/jobs/{job_id}/archive/download")
def download_job_archive(job_id: uuid.UUID, owner: uuid.UUID = Depends(current_user)):
    """Actually downloads the ZIP of a finished submission"""

    with Session(dao.engine) as session, session.begin():
        job = dao.get_job(session, owner, job_id)
        if job is None:
            backend.fail("Job not found.", 404)
        if job.kind != "submission" or job.status != "done":
            backend.fail("The submission ZIP is not available.", 404)
        result = storage.read_result(job)

    # A failed submission (build error, timeout...) has no ZIP
    if result is None or "archive" not in result:
        backend.fail("The submission ZIP is not available.", 404)
        
    archive_key = result["archive"]
    filename = archive_key.split("/")[-1]
    stream = storage.open_stream(archive_key)
    
    if stream is None:
        backend.fail("The submission ZIP is not available.", 404)
        
    return StreamingResponse(
        stream,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

# --- FRONTEND STUFF ---

app.mount("/", StaticFiles(directory=backend.FRONTEND, html=True), name="frontend")

# --- EXCEPTIONS STUFF ---

@app.exception_handler(ValueError)
def backend_error(request: Request, error: ValueError):
    """Answer like the original backend: {"error": message} with its status code, called by the backend.fail() function"""
    message, status = error.args[0]
    return JSONResponse({"error": message}, status_code=status)


@app.exception_handler(Exception)
def unexpected_error(request: Request, error: Exception):
    """Answer unexpected errors in the original format, without internal details."""
    return JSONResponse({"error": "Internal server error."}, status_code=500)