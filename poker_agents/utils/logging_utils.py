"""
Logging utilities for the poker game.
"""

from loguru import logger


def setup_logger(name: str = "poker_server", level: str = "INFO", log_file: str = "poker_game.log"):
    """
    Set up and configure a logger using loguru.
    
    Args:
        name: Name of the logger
        level: Logging level (default: "INFO")
        log_file: Path to the log file (default: "poker_game.log")
        
    Returns:
        Configured logger
    """
    # # Remove any existing handlers
    # logger.remove()
    
    # # Add console handler
    # logger.add(
    #     sys.stderr,
    #     format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> - <blue>{name}</blue> - <level>{level}</level> - <level>{message}</level>",
    #     level=level,
    # )
    
    # Add file handler
    logger.add(
        log_file,
        rotation="10 MB",  # Rotate file when it reaches 10MB
        retention="1 week",  # Keep logs for 1 week
        compression="zip",  # Compress rotated logs
        format="{time:YYYY-MM-DD HH:mm:ss} - {name} - {level} - {message}",
        # level=level,
    )
    
    return logger

logger = setup_logger()

def get_logger():
    """
    Get a logger instance for the poker game.
    
    Returns:
        Logger instance
    """
    return logger
