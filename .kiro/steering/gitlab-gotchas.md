---
inclusion: fileMatch
fileMatchPattern: ["**/.gitlab-ci.yml", "**/.gitlab/**"]
---

# GitLab gotchas

Add a line here each time a GitLab task goes wrong. Keep it short.

- List calls default to small pages. Set `per_page` deliberately and stop paging once the question is answered.
- Use the numeric project ID or the full path with URL encoding where a tool asks for it.
- An MR IID is not an issue IID and not a global ID. Name the type when handing off.
- Pipeline status can lag. Read the failing job log, not only the pipeline summary.
- Job logs are large. Read the tail around the failure and cite the job ID, do not paste the log.
- Do not try to recover masked or protected CI variables from logs.
