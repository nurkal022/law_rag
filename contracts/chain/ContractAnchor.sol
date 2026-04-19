// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract ContractAnchor {
    struct Anchor {
        bytes32 docHash;
        uint256 timestamp;
        bytes32 signersHash;
        uint8 signatureCount;
        bytes32 pkcs7Hash;
        address recorder;
    }

    mapping(bytes32 => Anchor) public anchors;
    event Anchored(bytes32 indexed docHash, address indexed by, uint256 when, uint8 signatures);

    function anchor(
        bytes32 docHash,
        bytes32 signersHash,
        uint8 signatureCount,
        bytes32 pkcs7Hash
    ) external {
        require(anchors[docHash].timestamp == 0, "already anchored");
        anchors[docHash] = Anchor(docHash, block.timestamp, signersHash, signatureCount, pkcs7Hash, msg.sender);
        emit Anchored(docHash, msg.sender, block.timestamp, signatureCount);
    }

    function verify(bytes32 docHash) external view returns (bool exists, uint256 when, uint8 sigs) {
        Anchor memory a = anchors[docHash];
        return (a.timestamp != 0, a.timestamp, a.signatureCount);
    }
}
