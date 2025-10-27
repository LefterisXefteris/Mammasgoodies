import json
import urllib.parse
import boto3
import base64
import pandas as pd
import openpyxl
from io import BytesIO

s3 = boto3.client('s3')
bedrock = boto3.client('bedrock-runtime', region_name='eu-west-2')

region = "eu-west-2"
supported_image_types = ["jpeg", "png", "jpg"]

def call_bedrock(region, image_base64, image_type):
    
    if image_type == 'jpg':
        media_type = 'image/jpeg'
    else:
        media_type = f'image/{image_type}'
    

    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 2048,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": image_base64,
                        },
                    },
                    {
                        "type": "text",
                        "text": """Extract all tabular data from this image and return ONLY valid JSON.

Requirements:
- Return pure JSON only, no markdown, no explanations
- Format as an array of objects where each object is a table row
- Use column headers from the image as JSON keys
- Start with [ and end with ]
- Do not wrap in code blocks

Example:
[
  {"name": "John", "age": 30, "city": "NYC"},
  {"name": "Jane", "age": 25, "city": "LA"}
]"""
                    }
                ],
            }
        ],
    }
    
    response = bedrock.invoke_model(
        modelId='anthropic.claude-3-7-sonnet-20250219-v1:0',
        body=json.dumps(request_body)
    )
    
    response_body = json.loads(response['body'].read())
    return response_body
    


def lambda_handler(event, context):
    try:
        
        bucket = event['Records'][0]['s3']['bucket']['name']
        key = urllib.parse.unquote_plus(event['Records'][0]['s3']['object']['key'], encoding='utf-8')
        
        
        file_extension = key.split('.')[-1].lower()
        if file_extension not in supported_image_types:
            return {
                'statusCode': 400,
                'body': json.dumps(f'Unsupported image type: {file_extension}')
            }
        
        
        response = s3.get_object(Bucket=bucket, Key=key)
        image_content = response['Body'].read()
        
        
        image_base64 = base64.b64encode(image_content).decode('utf-8')
        
        
        result = call_bedrock(region, image_base64, file_extension)
        
        
        extracted_data = result['content'][0]['text']

        data = json.loads(extracted_data)

        df = pd.DataFrame(data)
        excel_buffer = BytesIO()
        df.to_excel(excel_buffer, index=False, engine='openpyxl')
        excel_buffer.seek(0)

        original_filename = key.split('/')[-1]
        excel_filename = original_filename.rsplit('.', 1)[0] + '.xlsx'
        excel_key = f'excels/{excel_filename}'


        s3.put_object(
            Bucket=bucket,
            Key=excel_key,
            Body=excel_buffer.getvalue(),
            ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

        
        print(f"Excel file uploaded to s3://{bucket}/{excel_key}")

        return {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'Successfully processed image',
                'excel_file': excel_key,
                'extracted_data': extracted_data[:500]
            })
        }
        
    except Exception as e:
        print(f'Error: {str(e)}')
        print(f'Error processing object {key} from bucket {bucket}.')
        raise e


