import boto3
import logging
from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

logger = logging.getLogger(__name__)

def get_s3_client():
    return boto3.client(
        's3',
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_S3_REGION_NAME,
        endpoint_url=settings.AWS_S3_ENDPOINT_URL
    )

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def presigned_url(request):
    filename = request.data.get('filename')
    content_type = request.data.get('content_type')
    prefix = request.data.get('prefix', 'products')

    if not filename or not content_type:
        return Response(
            {'detail': 'filename and content_type are required'}, 
            status=status.HTTP_400_BAD_REQUEST
        )

    s3 = get_s3_client()
    key = f"{prefix}/{filename}"

    # Let the client upload directly to S3 using a temporary signed URL.
    try:
        url = s3.generate_presigned_url(
            'put_object',
            Params={
                'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
                'Key': key,
                'ContentType': content_type
            },
            ExpiresIn=3600
        )
        return Response({'url': url, 'key': key})
    except Exception as e:
        logger.error(str(e))
        return Response({'detail': 'Unexpected error generating presigned URL'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def delete_file(request):
    key = request.data.get('key')

    if not key:
        return Response(
            {'detail': 'key is required'}, 
            status=status.HTTP_400_BAD_REQUEST
        )

    s3 = get_s3_client()

    try:
        s3.delete_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=key
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
    except Exception as e:
        logger.error(str(e))
        return Response({'detail': 'Unexpected error deleting file'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
