{{- define "chartside.name" -}}{{ .Release.Name }}-chartside{{- end }}

{{- define "chartside.labels" -}}
app.kubernetes.io/part-of: chartside
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end }}

{{- define "chartside.dbHost" -}}
{{- if .Values.postgres.enabled -}}{{ include "chartside.name" . }}-postgres{{- else -}}{{ required "database.externalHost is required when postgres.enabled is false" .Values.database.externalHost }}{{- end -}}
{{- end }}

{{- define "chartside.podSecurity" -}}
runAsNonRoot: true
seccompProfile:
  type: RuntimeDefault
{{- end }}

{{- define "chartside.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: ["ALL"]
{{- end }}
