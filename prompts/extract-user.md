Today is {{ $now.toFormat('yyyy-LL-dd') }}.
Receipt image attached: {{ $json.has_image ? 'yes' : 'no (text-only submission)' }}.

<employee_comment>
{{ $json.clean_comment || '(no comment)' }}
</employee_comment>

Return only the JSON object.
