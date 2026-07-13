"""
Shared XML utilities for phonebook sync
"""

import xml.etree.ElementTree as ET
from xml.dom import minidom
from datetime import datetime
import uuid


def create_sync_xml(source, contacts, files):
    """
    Create XML for syncing contacts and files.

    Args:
        source: "internal" or "external"
        contacts: List of contact dicts with keys: sync_id, name, phone, email, company, modified_at
        files: List of file dicts with keys: sync_id, contact_sync_id, filename, file_size, checksum

    Returns:
        XML string
    """
    root = ET.Element('phonebook_sync')

    # Metadata
    metadata = ET.SubElement(root, 'metadata')
    ET.SubElement(metadata, 'source').text = source
    ET.SubElement(metadata, 'timestamp').text = datetime.utcnow().isoformat() + 'Z'
    ET.SubElement(metadata, 'sync_id').text = str(uuid.uuid4())
    ET.SubElement(metadata, 'file_count').text = str(len(files))

    total_size = sum(f.get('file_size', 0) for f in files)
    ET.SubElement(metadata, 'total_file_size').text = str(total_size)

    # Contacts
    contacts_elem = ET.SubElement(root, 'contacts')
    for contact in contacts:
        contact_elem = ET.SubElement(contacts_elem, 'contact')
        ET.SubElement(contact_elem, 'sync_id').text = contact.get('sync_id', str(uuid.uuid4()))
        ET.SubElement(contact_elem, 'name').text = contact.get('name', '')
        ET.SubElement(contact_elem, 'phone').text = contact.get('phone', '')
        ET.SubElement(contact_elem, 'email').text = contact.get('email', '')
        ET.SubElement(contact_elem, 'company').text = contact.get('company', '')
        ET.SubElement(contact_elem, 'modified_at').text = contact.get('modified_at', datetime.utcnow().isoformat() + 'Z')

    # Files
    files_elem = ET.SubElement(root, 'files')
    for file in files:
        file_elem = ET.SubElement(files_elem, 'file')
        ET.SubElement(file_elem, 'sync_id').text = file.get('sync_id', str(uuid.uuid4()))
        ET.SubElement(file_elem, 'contact_sync_id').text = file.get('contact_sync_id', '')
        ET.SubElement(file_elem, 'filename').text = file.get('filename', '')
        ET.SubElement(file_elem, 'file_size').text = str(file.get('file_size', 0))
        ET.SubElement(file_elem, 'checksum').text = file.get('checksum', '')

    # Pretty print
    xml_str = minidom.parseString(ET.tostring(root)).toprettyxml(indent="  ")
    # Remove the XML declaration and extra blank lines
    xml_str = '\n'.join([line for line in xml_str.split('\n') if line.strip()])
    return xml_str


def parse_sync_xml(xml_string):
    """
    Parse XML for syncing contacts and files.

    Returns:
        Dict with keys: source, timestamp, sync_id, file_count, total_file_size, contacts, files
    """
    root = ET.fromstring(xml_string)

    metadata = root.find('metadata')

    result = {
        'source': metadata.findtext('source', ''),
        'timestamp': metadata.findtext('timestamp', ''),
        'sync_id': metadata.findtext('sync_id', ''),
        'file_count': int(metadata.findtext('file_count', '0')),
        'total_file_size': int(metadata.findtext('total_file_size', '0')),
        'contacts': [],
        'files': []
    }

    # Parse contacts
    contacts_elem = root.find('contacts')
    if contacts_elem is not None:
        for contact_elem in contacts_elem.findall('contact'):
            contact = {
                'sync_id': contact_elem.findtext('sync_id', ''),
                'name': contact_elem.findtext('name', ''),
                'phone': contact_elem.findtext('phone', ''),
                'email': contact_elem.findtext('email', ''),
                'company': contact_elem.findtext('company', ''),
                'modified_at': contact_elem.findtext('modified_at', '')
            }
            result['contacts'].append(contact)

    # Parse files
    files_elem = root.find('files')
    if files_elem is not None:
        for file_elem in files_elem.findall('file'):
            file = {
                'sync_id': file_elem.findtext('sync_id', ''),
                'contact_sync_id': file_elem.findtext('contact_sync_id', ''),
                'filename': file_elem.findtext('filename', ''),
                'file_size': int(file_elem.findtext('file_size', '0')),
                'checksum': file_elem.findtext('checksum', '')
            }
            result['files'].append(file)

    return result
