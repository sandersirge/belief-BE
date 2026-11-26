{{/*
Labels added to every object. The Deployment selectors stay `app: <name>` only: a selector cannot be
changed on an existing Deployment, and these names were created by kubectl before Helm.
*/}}
{{- define "belief-be.labels" -}}
app.kubernetes.io/part-of: belief
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end }}
