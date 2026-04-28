import os
import time
import subprocess
import logging
import json
from dotenv import load_dotenv

import yandexcloud
from yandex.cloud.compute.v1.instance_service_pb2 import StartInstanceRequest
from yandex.cloud.compute.v1.instance_service_pb2_grpc import InstanceServiceStub

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load configuration
load_dotenv()

INSTANCE_ID = os.getenv('INSTANCE_ID')
TARGET_IP = os.getenv('TARGET_IP')
KEY_FILE = os.getenv('KEY_FILE')
PING_INTERVAL = int(os.getenv('PING_INTERVAL', 60))
MAX_FAILURES = int(os.getenv('MAX_FAILURES', 3))

def ping(host):
    """
    Returns True if host responds to a ping request.
    Works for both Windows and Linux.
    """
    # Ping parameters: -n 1 for Windows, -c 1 for Unix-like
    param = '-n' if os.name == 'nt' else '-c'
    command = ['ping', param, '1', host]
    
    try:
        # We don't want to see the output of the ping, just the exit code
        result = subprocess.run(
            command, 
            stdout=subprocess.DEVNULL, 
            stderr=subprocess.DEVNULL, 
            timeout=5
        )
        return result.returncode == 0
    except Exception as e:
        logger.error(f"Error during ping: {e}")
        return False

def start_instance(instance_id, key_file_path):
    """
    Triggers Yandex Cloud API to start the specified instance.
    """
    try:
        with open(key_file_path, 'r') as f:
            sa_key = json.load(f)

        sdk = yandexcloud.SDK(service_account_key=sa_key)
        instance_service = sdk.client(InstanceServiceStub)
        
        logger.info(f"Attempting to start instance {instance_id}...")
        operation = instance_service.Start(StartInstanceRequest(instance_id=instance_id))
        
        # Wait for operation to complete (optional but helpful for feedback)
        logger.info(f"Start operation initiated (ID: {operation.id}). Waiting for completion...")
        sdk.wait_operation_and_get_result(operation.id)
        logger.info(f"Instance {instance_id} started successfully.")
        return True
    except Exception as e:
        logger.error(f"Failed to start instance: {e}")
        return False

def main():
    if not all([INSTANCE_ID, TARGET_IP, KEY_FILE]):
        logger.error("Missing configuration. Please check your .env file.")
        return

    logger.info(f"Starting monitor for {TARGET_IP} (Instance: {INSTANCE_ID})")
    
    failure_count = 0
    
    while True:
        if ping(TARGET_IP):
            if failure_count > 0:
                logger.info(f"Host {TARGET_IP} is back online.")
            failure_count = 0
        else:
            failure_count += 1
            logger.warning(f"Ping failed for {TARGET_IP}. Failure count: {failure_count}/{MAX_FAILURES}")
            
            if failure_count >= MAX_FAILURES:
                logger.error(f"Max failures reached. Triggering VM start.")
                success = start_instance(INSTANCE_ID, KEY_FILE)
                if success:
                    # Reset failure count after successful start trigger
                    # Give it some time to actually boot before next check
                    logger.info("Waiting 120 seconds for VM to boot before next check...")
                    time.sleep(120)
                    failure_count = 0
                else:
                    logger.error("Start command failed. Will retry in next interval.")
        
        time.sleep(PING_INTERVAL)

if __name__ == "__main__":
    main()
