param([string]$Dossier)
$action  = New-ScheduledTaskAction -Execute "$Dossier\windows\lancer-releve.bat" -WorkingDirectory $Dossier
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 9am
# StartWhenAvailable : si le PC est éteint le lundi à 9 h, le relevé part au prochain démarrage
$reglages = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskName "Veille prix Duhalle" -Action $action -Trigger $trigger -Settings $reglages -Force | Out-Null
Write-Host "Tache 'Veille prix Duhalle' enregistree (lundi 9 h)."
